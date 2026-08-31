"""Tests for the web-interface hardening: bounded/cancellable verification,
sample metadata, provenance, imports, exports and local history.

Covers regressions for the original "Verifying readings…" hang:
the API must answer within the configured deadline even when the engine
blocks, and a disconnected client must not strand the request.
"""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from web.execution import run_under_deadline
from web.history import HistoryStore
from web.main import app
from web.schemas import Reading, VerificationResult, VerifyRequest
from web.services.base import VerificationError, VerificationService


@pytest.fixture()
def client(tmp_path):
    """Isolated client with a private history database per test."""
    import web.main as main

    main._history = HistoryStore(str(tmp_path / "history.db"))
    with TestClient(app) as c:
        yield c
    main._history = None


@pytest.fixture()
def verify_payload():
    return {
        "sample_id": "S23",
        "metadata": {
            "description": "Village field 4",
            "collection_date": "2026-01-05",
            "testing_date": "2026-01-12",
            "laboratory": "Central Soil Lab",
            "operator": "A. Sharma",
            "location": "23.5N, 77.2E",
            "remarks": "collected after monsoon",
        },
        "readings": [
            {"parameter": "pH", "value": 7.2, "unit": ""},
            {"parameter": "EC", "value": 191.0, "unit": "dS/m"},
        ],
    }


def test_verify_echoes_metadata(client, verify_payload):
    resp = client.post("/api/verify", json=verify_payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "OK"
    assert data["provenance"]["app_version"]
    assert data["provenance"]["policy_version"]
    assert data["provenance"]["config_name"]
    meta = data["verification"]["metadata"]
    sent = {k: v for k, v in verify_payload["metadata"].items() if v}
    for k, v in sent.items():
        assert meta[k] == v
    assert meta["testing_date"] == "2026-01-12"
    assert data["history_id"] >= 1


def test_verify_rejects_invalid_metadata_date(client, verify_payload):
    verify_payload["metadata"]["testing_date"] = "not-a-date"
    resp = client.post("/api/verify", json=verify_payload)
    assert resp.status_code == 422, resp.text


def test_verify_rejects_overlong_metadata_description(client, verify_payload):
    verify_payload["metadata"]["description"] = "x" * 300
    resp = client.post("/api/verify", json=verify_payload)
    assert resp.status_code == 422, resp.text


class HangingService(VerificationService):
    def verify(self, request):
        time.sleep(5)
        return None


def test_timeout_returns_504_instead_of_hanging(client, monkeypatch):
    import web.main as main

    monkeypatch.setattr(main, "_verify_timeout", lambda: 0.4)
    monkeypatch.setattr(main, "_service", HangingService())
    start = time.monotonic()
    resp = client.post("/api/verify", json={
        "sample_id": "H1",
        "readings": [{"parameter": "pH", "value": 7.0}],
    })
    elapsed = time.monotonic() - start

    assert resp.status_code == 504, resp.text
    payload = resp.json()
    assert payload["status"] == "TIMEOUT"
    assert payload["verification"] is None
    assert payload["error"]["message"]
    assert payload["error"]["timeout_seconds"] == 0.4
    assert elapsed < 5.0, f"timeout surfaced only after {elapsed:.1f}s"


def test_engine_error_returns_502(client, monkeypatch):
    import web.main as main

    class ExplodingService(VerificationService):
        def verify(self, request):
            raise VerificationError("engine exploded")

    monkeypatch.setattr(main, "_service", ExplodingService())
    resp = client.post("/api/verify", json={
        "sample_id": "E1",
        "readings": [{"parameter": "pH", "value": 7.0}],
    })

    assert resp.status_code == 502, resp.text
    payload = resp.json()
    assert payload["status"] == "ERROR"
    assert payload["verification"] is None


def test_unexpected_engine_exception_returns_502(client, monkeypatch):
    import web.main as main

    class ExplodingService(VerificationService):
        def verify(self, request):
            raise RuntimeError("crash")

    monkeypatch.setattr(main, "_service", ExplodingService())
    resp = client.post("/api/verify", json={
        "sample_id": "E2",
        "readings": [{"parameter": "pH", "value": 7.0}],
    })

    assert resp.status_code == 502, resp.text
    assert resp.json()["status"] == "ERROR"


class _FakeService(VerificationService):
    def __init__(self, result, delay=0.0):
        self._result = result
        self._delay = delay

    def verify(self, request):
        time.sleep(self._delay)
        return self._result


def _make_request():
    return VerifyRequest(sample_id="T1",
                         readings=[Reading(parameter="pH", value=7.0)])


async def _no_disconnect():
    return False


async def _disconnect():
    return True


def test_run_under_deadline_ok():
    outcome, result = asyncio.run(run_under_deadline(
        _FakeService("RESULT", delay=0.01), _make_request(), 10.0,
        _no_disconnect))
    assert outcome == "ok"
    assert result == "RESULT"


def test_run_under_deadline_timeout():
    outcome, result = asyncio.run(run_under_deadline(
        _FakeService("RESULT", delay=2.0), _make_request(), 0.05,
        _no_disconnect))
    assert outcome == "timeout"
    assert result is None


def test_run_under_deadline_cancelled():
    outcome, result = asyncio.run(run_under_deadline(
        _FakeService("RESULT", delay=2.0), _make_request(), 10.0,
        _disconnect))
    assert outcome == "cancelled"
    assert result is None


def test_import_preview_csv(client):
    resp = client.post("/api/import/preview", json={
        "format": "csv",
        "content": "Sample_ID,Description,pH,EC,Zn\nS23,village,7.2,191,0.9\n",
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["has_errors"] is False
    assert data["sample_id"] == "S23"
    assert data["metadata"]["description"] == "village"
    readings = {r["parameter"]: r for r in data["readings"]}
    assert readings["pH"]["value"] == 7.2
    assert readings["EC"]["value"] == 191.0


def test_import_preview_csv_reports_issues(client):
    resp = client.post("/api/import/preview", json={
        "format": "csv",
        "content": "Sample_ID,pH,EC,Bogus\nS23,abc,191,x\n",
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["has_errors"] is True
    severities = [i["severity"] for i in data["issues"]]
    assert "error" in severities  # non-numeric pH
    assert "warning" in severities  # unknown column Bogus
    assert all(i["parameter"] in (None, "pH", "Bogus") for i in data["issues"])


def test_import_preview_json_flat(client):
    resp = client.post("/api/import/preview", json={
        "format": "json",
        "content": json.dumps({"sample_id": "S9", "pH": 7.3, "N": "350",
                               "Location": "field"}),
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["has_errors"] is False
    assert data["sample_id"] == "S9"
    assert data["metadata"]["location"] == "field"
    readings = {r["parameter"]: r["value"] for r in data["readings"]}
    assert readings == {"pH": 7.3, "N": 350.0}


def test_import_preview_json_request_shaped(client):
    resp = client.post("/api/import/preview", json={
        "format": "json",
        "content": json.dumps({
            "sample_id": "S1",
            "metadata": {"testing_date": "2026-02-01", "laboratory": "Lab X"},
            "readings": [{"parameter": "K", "value": 250, "unit": "kg/ha"}],
        }),
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["has_errors"] is False
    assert data["metadata"]["testing_date"] == "2026-02-01"
    assert data["metadata"]["laboratory"] == "Lab X"
    reading = data["readings"][0]
    assert reading["parameter"] == "K"
    assert reading["unit"] == "kg/ha"


def test_import_preview_json_bad_date_is_error(client):
    resp = client.post("/api/import/preview", json={
        "format": "json",
        "content": json.dumps({
            "metadata": {"testing_date": "not-a-date"},
            "readings": [{"parameter": "pH", "value": 7}],
        }),
    })
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["has_errors"] is True
    assert "testing_date" in json.dumps(data["issues"])


def test_history_lifecycle(client, verify_payload):
    resp = client.post("/api/verify", json=verify_payload)
    history_id = resp.json()["history_id"]
    assert history_id >= 1

    listing = client.get("/api/history")
    assert listing.status_code == 200
    records = listing.json()["records"]
    assert any(r["id"] == history_id for r in records)
    assert records[0]["status"] == "OK"
    assert records[0]["verdict"]

    one = client.get(f"/api/history/{history_id}")
    assert one.status_code == 200
    assert one.json()["payload"]["sample_id"] == "S23"
    assert one.json()["response"]["status"] == "OK"
    assert one.json()["response"]["verification"]["sample_id"] == "S23"

    deleted = client.delete(f"/api/history/{history_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/history/{history_id}").status_code == 404


def test_history_persists_across_restarts(tmp_path):
    store = HistoryStore(str(tmp_path / "hist.db"))
    store.save(request_id="r1", sample_id="P1", backend="b", mode="live",
               status="OK", verdict="Verified", payload={"readings": []},
               response={"status": "OK"})
    reopened = HistoryStore(str(tmp_path / "hist.db"))
    records = reopened.list()
    assert len(records) == 1
    assert records[0]["sample_id"] == "P1"


def test_exports_from_stored_response(client, verify_payload):
    resp = client.post("/api/verify", json=verify_payload)
    history_id = resp.json()["history_id"]

    as_json = client.get(f"/api/history/{history_id}/export?format=json")
    assert as_json.status_code == 200
    assert as_json.headers["content-type"].startswith("application/json")
    assert as_json.json()["verification"]["sample_id"] == "S23"

    as_csv = client.get(f"/api/history/{history_id}/export?format=csv")
    assert as_csv.status_code == 200
    assert as_csv.headers["content-type"].startswith("text/csv")
    assert "sample_id" in as_csv.text
    assert "S23" in as_csv.text
    assert "pH" in as_csv.text

    as_html = client.get(f"/api/history/{history_id}/export?format=html")
    assert as_html.status_code == 200
    assert as_html.headers["content-type"].startswith("text/html")
    assert "S23" in as_html.text
    assert "<table" in as_html.text


def test_process_isolation_verify_s01():
    request = VerifyRequest(sample_id="S01", readings=[
        Reading(parameter=param, value=value)
        for param, value in {
            "pH": 6.6, "EC": 191.0, "OC": 0.5, "N": 350.0, "P": 10.0,
            "K": 270.0, "S": 12.0, "Zn": 0.9, "Fe": 8.0, "Cu": 1.0,
            "Mn": 5.0, "B": 0.6,
        }.items()
    ])
    from web.services.local_service import LocalVerificationService

    service = LocalVerificationService(isolation="process")
    response = service.verify(request)
    assert response.status == "OK"
    assert isinstance(response.verification, VerificationResult)
    assert response.verification.sample_id == "S01"