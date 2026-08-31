"""SoilVerify.AI local web application (FastAPI entry point).

Run locally with:

    python -m uvicorn web.main:app --host 127.0.0.1 --port 8000

The app serves a static browser UI and exposes the verification API:

    GET  /api/health                    -> service status + provenance
    GET  /api/parameters                -> configurable Soil Health Card parameter definitions
    GET  /api/example                   -> bundled example readings (S01)
    POST /api/verify                    -> verify readings against SoilVerify.AI
    POST /api/import/preview            -> validate an imported CSV / JSON file
    GET  /api/history                   -> saved verification attempts
    GET  /api/history/{id}              -> one saved attempt (payload + response)
    DELETE /api/history/{id}            -> delete one saved attempt
    GET  /api/history/{id}/export       -> export a saved response (json|csv|html)

Interactive API documentation is served at /docs.

Config (see .env.example):

    SOILVERIFY_BACKEND=local            -> real SoilVerify.AI pipeline (default)
    SOILVERIFY_BACKEND=mock             -> canned, clearly-marked demo responses
    SOILVERIFY_VERIFY_TIMEOUT_SECONDS   -> wall-clock deadline for a verification
    SOILVERIFY_ENGINE_MODE              -> thread (default) or process (isolated)
    SOILVERIFY_HISTORY_PATH             -> SQLite file used for local history

Verification is always bounded: the request races engine completion against a
configurable deadline and client-disconnect detection, so the browser can
never remain on "Verifying readings…" indefinitely. A timeout or cancellation
is reported with a distinct status (TIMEOUT / CANCELLED / ERROR) - never as a
fake verification outcome.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(PROJECT_ROOT / ".env")

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402

from main import EXAMPLE_S01  # noqa: E402
from web import __version__  # noqa: E402
from web.execution import run_under_deadline  # noqa: E402
from web.exports import response_to_csv, response_to_html, response_to_json  # noqa: E402
from web.history import HistoryStore  # noqa: E402
from web.imports import parse_import  # noqa: E402
from web.schemas import (  # noqa: E402
    ExampleResponse,
    ImportPreview,
    ImportPreviewRequest,
    ParametersResponse,
    Reading,
    VerifyRequest,
    VerifyResponse,
)
from web.services.base import (  # noqa: E402
    VerificationCancelled,
    VerificationError,
    VerificationTimeout,
)
from web.services.local_service import LocalVerificationService  # noqa: E402
from web.services.mock_service import MockVerificationService  # noqa: E402

logger = logging.getLogger("soilverify.web")

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX_HTML = STATIC_DIR / "index.html"

app = FastAPI(
    title="SoilVerify.AI Web Interface",
    description="Local browser interface for SoilVerify.AI soil-testing "
                "verification. Interactive API documentation.",
    version=__version__,
)

# Backend / history selection (both cached after first use).
_service = None
_history = None


def get_service():
    """Return the configured verification backend adapter."""
    global _service
    if _service is None:
        backend = os.getenv("SOILVERIFY_BACKEND", "local").strip().lower()
        if backend == "mock":
            _service = MockVerificationService()
        else:
            _service = LocalVerificationService()
    return _service


def get_history_store() -> HistoryStore:
    """Return the SQLite-backed local history store."""
    global _history
    if _history is None:
        default_path = PROJECT_ROOT / ".soilverify_history.db"
        _history = HistoryStore(os.getenv("SOILVERIFY_HISTORY_PATH", default_path))
    return _history


def _verify_timeout() -> float:
    """Wall-clock deadline (seconds) for a single verification."""
    raw = os.getenv("SOILVERIFY_VERIFY_TIMEOUT_SECONDS", "30")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = 30.0
    return max(0.1, min(value, 3600.0))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _finalise(result: VerifyResponse, request_id: str, generated_at: str,
              latency_ms: int) -> VerifyResponse:
    result.request_id = request_id
    result.generated_at = generated_at
    result.latency_ms = latency_ms
    return result


def _failure_response(request: VerifyRequest, status: str, error_type: str,
                      message: str, timeout: float | None,
                      http_status: int, latency_ms: int = 0,
                      detail: str | None = None,
                      request_id: str | None = None):
    """Build a schema-conformant non-verification response."""
    service = get_service()
    response = VerifyResponse(
        request_id=request_id or uuid.uuid4().hex,
        generated_at=_now(),
        latency_ms=latency_ms,
        backend=service.backend_name,
        mode=service.mode,
        status=status,  # type: ignore[arg-type]
        provenance=service.provenance(),
        verification=None,
        error={
            "type": error_type,
            "message": message,
            "detail": detail,
            **(dict(timeout_seconds=timeout) if timeout is not None else {}),
        },
    )
    _save_history(request, response)
    return JSONResponse(status_code=http_status,
                        content=response.model_dump(mode="json"))


def _record_verdict(response: VerifyResponse) -> str:
    verification = response.verification
    if verification is None:
        return ""
    status = verification.overall_status
    return str(status.verdict if status is not None else "")


def _save_history(request: VerifyRequest, response: VerifyResponse) -> None:
    try:
        verified = get_history_store().save(
            request_id=response.request_id,
            sample_id=request.sample_id,
            backend=response.backend,
            mode=response.mode,
            status=response.status,
            verdict=_record_verdict(response),
            payload=request.model_dump(mode="json"),
            response=response.model_dump(mode="json"),
        )
        response.history_id = verified
    except Exception as exc:  # noqa: BLE001 - history must never break verify
        logger.warning("Could not record verification in local history: %s", exc)


@app.get("/", include_in_schema=False)
def index():
    if not INDEX_HTML.exists():
        raise HTTPException(status_code=404, detail="Frontend not found.")
    return FileResponse(INDEX_HTML)


@app.get("/api/health")
def health():
    service = get_service()
    body = {
        "status": "ok",
        "backend": service.backend_name,
        "mode": service.mode,
        "version": __version__,
        "provenance": service.provenance().model_dump(mode="json"),
    }
    try:
        body["timeout_seconds"] = _verify_timeout()
    except Exception:  # noqa: BLE001
        pass
    return body


@app.get("/api/parameters", response_model=ParametersResponse)
def parameters():
    service = get_service()
    return ParametersResponse(
        backend=service.backend_name,
        mode=service.mode,
        parameters=service.parameter_definitions(),
    )


@app.get("/api/example", response_model=ExampleResponse)
def example():
    readings = []
    for param, value in EXAMPLE_S01.items():
        if param == "Sample_ID":
            continue
        try:
            numeric = float(str(value).replace(",", ""))
        except ValueError:
            continue
        readings.append(Reading(parameter=param, value=numeric, unit=""))
    return ExampleResponse(sample_id=str(EXAMPLE_S01.get("Sample_ID", "S01")),
                           readings=readings)


@app.post("/api/verify", response_model=VerifyResponse)
async def verify(request: VerifyRequest, fastapi_request: Request):
    """Verify readings with a hard deadline and client-cancel detection."""
    service = get_service()
    timeout = _verify_timeout()
    started = time.perf_counter()
    request_id = uuid.uuid4().hex
    logger.info("[VERIFY %s] received (sample=%r, %d readings)",
                request_id, request.sample_id, len(request.readings))
    logger.info("[VERIFY %s] engine started (backend=%s, mode=%s, timeout=%gs)",
                request_id, service.backend_name, service.mode, timeout)

    try:
        outcome, result = await run_under_deadline(
            service, request, timeout,
            lambda: fastapi_request.is_disconnected())
    except VerificationTimeout as exc:
        latency_ms = int(round((time.perf_counter() - started) * 1000))
        logger.warning("[VERIFY %s] timeout after %.1fs", request_id, timeout)
        return _failure_response(
            request, "TIMEOUT", "timeout", str(exc), timeout,
            http_status=504, latency_ms=latency_ms, request_id=request_id)
    except VerificationCancelled as exc:
        latency_ms = int(round((time.perf_counter() - started) * 1000))
        logger.info("[VERIFY %s] cancellation requested: %s", request_id, exc)
        return _failure_response(
            request, "CANCELLED", "cancelled", str(exc), None,
            http_status=499, latency_ms=latency_ms, request_id=request_id)
    except VerificationError as exc:
        latency_ms = int(round((time.perf_counter() - started) * 1000))
        logger.error("[VERIFY %s] engine error: %s", request_id, exc)
        return _failure_response(
            request, "ERROR", "engine_error", str(exc), None,
            http_status=502, latency_ms=latency_ms, request_id=request_id)
    except Exception as exc:  # noqa: BLE001 - unknown engine failures surface as a structured 502
        latency_ms = int(round((time.perf_counter() - started) * 1000))
        logger.exception("[VERIFY %s] unexpected engine error", request_id)
        return _failure_response(
            request, "ERROR", "engine_error", str(exc), None,
            http_status=502, latency_ms=latency_ms, request_id=request_id)

    latency_ms = int(round((time.perf_counter() - started) * 1000))

    if outcome == "cancelled":
        logger.info("[VERIFY %s] client disconnected before completion", request_id)
        return _failure_response(
            request, "CANCELLED", "cancelled",
            "Verification was cancelled before completion.", None,
            http_status=499, latency_ms=latency_ms, request_id=request_id)

    if outcome == "timeout":
        logger.warning("[VERIFY %s] timeout after %.1fs", request_id, timeout)
        return _failure_response(
            request, "TIMEOUT", "timeout",
            f"Verification exceeded the {timeout:g}s deadline. No result was "
            f"produced; this is NOT a not-verified verdict.", timeout,
            http_status=504, latency_ms=latency_ms, request_id=request_id)

    response = _finalise(result, request_id, _now(), latency_ms)
    _save_history(request, response)
    logger.info("[VERIFY %s] engine completed; response sent (%s, %dms)",
                request_id, response.status, latency_ms)
    return response


@app.post("/api/import/preview", response_model=ImportPreview)
def import_preview(req: ImportPreviewRequest):
    """Validate an imported CSV/JSON file and report every issue."""
    try:
        return parse_import(req.content, req.format)
    except Exception as exc:  # noqa: BLE001 - surfaced as a 422-style error
        raise HTTPException(status_code=422,
                            detail=f"Could not parse file: {exc}") from exc


@app.get("/api/history")
def history_list():
    return {"records": get_history_store().list()}


@app.get("/api/history/{record_id}")
def history_get(record_id: int):
    record = get_history_store().get(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="History record not found.")
    return record


@app.delete("/api/history/{record_id}")
def history_delete(record_id: int):
    if not get_history_store().delete(record_id):
        raise HTTPException(status_code=404, detail="History record not found.")
    return Response(status_code=204)


@app.get("/api/history/{record_id}/export")
def history_export(record_id: int, format: str = "json"):
    """Export a stored response in json, csv or print-friendly html."""
    record = get_history_store().get(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="History record not found.")
    response = record["response"] or {}
    sample = re.sub(r"[^A-Za-z0-9._-]+", "_",
                    str(response.get("verification", {}).get("sample_id", "sample")))
    base = f"soilverify_{sample}_{record_id}"

    if format == "csv":
        return Response(
            content=response_to_csv(response),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{base}.csv"'})
    if format == "html":
        return Response(
            content=response_to_html(response),
            media_type="text/html; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{base}.html"'})
    return Response(
        content=response_to_json(response),
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{base}.json"'})


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def main() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    host = os.getenv("SOILVERIFY_HOST", "127.0.0.1")
    port = int(os.getenv("SOILVERIFY_PORT", "8000"))
    uvicorn.run("web.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()