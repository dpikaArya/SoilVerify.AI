"""Diagnostic harness for the /api/verify hang report.

Times every stage of the verification request path exactly as the web API
uses it, independently of FastAPI/uvicorn.

    python tools/diagnose_verify.py [--timeout 30]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLE = {
    "pH": 8.82, "EC": 191, "OC": 1.5825, "N": 571, "P": 80.67, "K": 416,
    "S": 10.1, "Zn": 14.199, "Fe": 10.57, "Mn": 46.16, "Cu": 6, "B": 0.138,
}


def stage(name, fn, timeout):
    start = time.perf_counter()

    class _Done(Exception):
        pass

    result = {"value": None, "timeout": False}

    def runner():
        try:
            result["value"] = fn()
        except BaseException:  # surfaced below
            import traceback
            result["traceback"] = traceback.format_exc()

    import threading
    t = threading.Thread(target=runner, daemon=True)
    t.start()
    t.join(timeout)
    elapsed = time.perf_counter() - start
    if t.is_alive():
        result["timeout"] = True
    print(f"[DIAG] {name:<42} {elapsed:8.3f}s "
          f"{'TIMEOUT>' + str(timeout):>10}" if result["timeout"]
          else f"{elapsed:8.3f}s")
    if result.get("traceback"):
        print(result["traceback"])
    if result["timeout"]:
        raise SystemExit(f"HANG DETECTED at stage: {name}")
    return result["value"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeout", type=float, default=30.0)
    args = ap.parse_args()
    t = args.timeout

    import pandas as pd
    from analysis.config_loader import load_config, load_thresholds
    from analysis.pipeline import run_pipeline

    thresholds = stage("[WEB] load thresholds", load_thresholds, t)
    config = stage("[WEB] load config", load_config, t)

    def build_frame():
        row = {"Sample_ID": "S01"}
        for p, v in SAMPLE.items():
            row[p] = v
        return pd.DataFrame([row])

    df = stage("[WEB] build input frame", build_frame, t)

    def run_score():
        return run_pipeline(df, thresholds, config,
                            run_label="S01", original_df=df)

    result = stage("[SOILVERIFY] run_pipeline", run_score, t)

    from web.schemas import VerifyRequest
    from web.services.local_service import LocalVerificationService

    svc = stage("[WEB] instantiate LocalVerificationService",
                LocalVerificationService, t)

    def service_verify():
        readings = [{"parameter": p, "value": v} for p, v in SAMPLE.items()]
        req = VerifyRequest(sample_id="S01", readings=readings)
        return svc.verify(req)

    resp = stage("[WEB] LocalVerificationService.verify (full path)", service_verify, t)

    print("\n[DIAG] sample verdict:", resp.verification.overall_status.verdict,
          "/", resp.verification.overall_status.code)
    print("[DIAG] parameter count:", len(resp.verification.parameters))
    print("[DIAG] pipeline complete in <", args.timeout, "s - NO HANG in this process.")


if __name__ == "__main__":
    main()