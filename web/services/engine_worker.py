"""Disposable engine worker subprocess (used in ``SOILVERIFY_ENGINE_MODE=process``).

JSON protocol over stdio, one job per invocation:

    stdin : {"sample_id": str, "readings": [{parameter, value, unit, method,
             extraction, instrument}], "metadata": {SampleMetadata}|null}
    stdout: {"ok": true,  "response": {VerifyResponse-shaped dict}}
          | {"ok": false, "error": {"type", "message", "detail"}}

The worker never writes to stdout except the final JSON line; diagnostics go
to stderr. Running the engine out-of-process lets the web server hard-`kill`
a blocked verification instead of leaving a runaway thread behind.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from analysis.config_loader import PARAM_ORDER  # noqa: E402
from web.schemas import VerifyRequest  # noqa: E402
from web.services.local_service import LocalVerificationService  # noqa: E402


def _run() -> None:
    raw = sys.stdin.read()
    job = json.loads(raw)

    svc = LocalVerificationService(isolation="thread")
    request = VerifyRequest.model_validate({
        "sample_id": job["sample_id"],
        "readings": job["readings"],
        "metadata": job.get("metadata"),
    })
    response = svc.run_in_process(request)
    out = {"ok": True, "response": response.model_dump(mode="json")}
    json.dump(out, sys.stdout)
    sys.stdout.flush()


def main() -> int:
    try:
        _run()
        return 0
    except Exception as exc:  # noqa: BLE001 - always answer the parent
        error = {
            "type": "engine_error",
            "message": f"SoilVerify.AI engine failed: {exc}",
            "detail": traceback.format_exc(limit=5),
        }
        json.dump({"ok": False, "error": error}, sys.stdout)
        sys.stdout.flush()
        return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)