"""HTTP load + fuzz diagnostic for the /api/verify hang report.

Spawns a real uvicorn server and submits many /api/verify requests
(including malformed / edge-case payloads), timing each. Exits non-zero with
a HANG finding if any request exceeds the timeout.
"""

from __future__ import annotations

import concurrent.futures
import json
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8973
BASE = f"http://127.0.0.1:{PORT}"
TIMEOUT = 30.0

SAMPLE = ["pH", "EC", "OC", "N", "P", "K", "S", "Zn", "Fe", "Mn", "Cu", "B"]


def get(path, timeout):
    req = urllib.request.Request(BASE + path, method="GET")
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
    return time.perf_counter() - start, resp.status, body


def post(path, payload, timeout):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read()
    return time.perf_counter() - start, resp.status, body


def main():
    import tempfile
    logfile = tempfile.NamedTemporaryFile(
        mode="w+t", suffix=".log", delete=False, encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "web.main:app",
         "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning"],
        cwd=ROOT,
        stdout=logfile,
        stderr=subprocess.STDOUT,
    )
    server_log = logfile.name
    logfile.close()
    try:
        for _ in range(50):
            if proc.poll() is not None:
                break
            try:
                get("/api/health", 5)
                break
            except Exception:
                time.sleep(0.2)
        else:
            print("server did not become healthy")
            try:
                print(Path(server_log).read_text(encoding="utf-8")[-3000:])
            except Exception:
                pass
            sys.exit(2)
        if proc.poll() is not None:
            print("server process exited early; log tail:")
            try:
                print(Path(server_log).read_text(encoding="utf-8")[-3000:])
            except Exception:
                pass
            sys.exit(2)

        payloads = []

        # valid full example
        payloads.append(("valid-example", {"sample_id": "S01", "readings": [
            {"parameter": p, "value": v} for p, v in [
                ("pH", 8.82), ("EC", 191), ("OC", 1.5825), ("N", 571),
                ("P", 80.67), ("K", 416), ("S", 10.1), ("Zn", 14.199),
                ("Fe", 10.57), ("Mn", 46.16), ("Cu", 6), ("B", 0.138),
            ]]}))
        # single parameter
        payloads.append(("single-ph", {"sample_id": "S01", "readings": [
            {"parameter": "pH", "value": 7.2}]}))
        # all blank
        payloads.append(("all-blank", {"sample_id": "S01", "readings": [
            {"parameter": p, "value": None} for p in SAMPLE]}))
        # extremes
        for name, val in [("huge", 1e300), ("tiny", 1e-300), ("zero", 0.0),
                          ("negative", -123.0), ("near-inf", 1e308)]:
            payloads.append((f"extreme-{name}", {"sample_id": "S", "readings": [
                {"parameter": "EC", "value": val}]}))
        # duplicates / unknown / non-numeric
        payloads.append(("dup", {"sample_id": "S", "readings": [
            {"parameter": "pH", "value": 7.0}, {"parameter": "pH", "value": 8.0}]}))
        payloads.append(("unknown", {"sample_id": "S", "readings": [
            {"parameter": "BOGUS", "value": 1}]}))
        payloads.append(("non-numeric", {"sample_id": "S", "readings": [
            {"parameter": "pH", "value": "abc"}]}))
        payloads.append(("empty-readings", {"sample_id": "S", "readings": []}))
        # method lineage
        payloads.append(("n-lineage", {"sample_id": "S", "readings": [
            {"parameter": "N", "value": 350.0, "unit": "kg/ha",
             "method": "alkaline permanganate distillation"}]}))
        # random fuzz (valid parameter names, random finite values) x 40
        rng = random.Random(42)
        for i in range(40):
            n = rng.randint(1, 12)
            chosen = rng.sample(SAMPLE, n)
            readings = [{"parameter": p,
                         "value": rng.choice([rng.uniform(-100, 1e4),
                                              rng.uniform(0, 100),
                                              None])}
                        for p in chosen]
            payloads.append((f"fuzz-{i}", {"sample_id": f"F{i}", "readings": readings}))

        slowest = 0.0
        hung = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futures = {ex.submit(post, "/api/verify", p, TIMEOUT): name
                       for name, p in payloads}
            for fut in concurrent.futures.as_completed(futures):
                name = futures[fut]
                try:
                    elapsed, status, body = fut.result()
                    slowest = max(slowest, elapsed)
                    try:
                        payload = json.loads(body)
                        verdict = payload.get("verification", {}).get(
                            "overall_status", {}).get("verdict")
                    except Exception:
                        verdict = "n/a"
                    print(f"[HTTP] {name:<20} {status} {elapsed:7.3f}s {verdict}")
                except concurrent.futures.TimeoutError:
                    hung.append(name)
                    print(f"[HTTP] {name:<20} HUNG > {TIMEOUT}s")
                except Exception as exc:
                    print(f"[HTTP] {name:<20} ERROR {exc!r}")

        print(f"\n[HTTP] slowest request: {slowest:.3f}s over "
              f"{len(payloads)} requests")
        if hung:
            print(f"[HTTP] HUNG REQUESTS: {hung}")
            sys.exit(1)
        print("[HTTP] no hung requests.")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()