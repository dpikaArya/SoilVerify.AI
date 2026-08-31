"""Real-browser end-to-end tests for the SoilVerify.AI web interface.

Runs the ACTUAL browser frontend (headless Microsoft Edge via Playwright)
against a REAL uvicorn server, exercising the shipped index.html/app.js:

  1. SUCCESS  - real SoilVerify.AI engine -> result renders, spinner clears
  2. CANCEL   - controlled hanging engine -> Cancel aborts, spinner clears
  3. TIMEOUT  - controlled hanging engine + short server deadline -> spinner clears
  4. ERROR    - controlled engine crash -> error banner, spinner clears

The controlled-hang/crash hooks are enabled ONLY through the test-only
environment variables SOILVERIFY_TEST_HANG_SECONDS / SOILVERIFY_TEST_RAISE_ERROR.

Usage:
    python tools/e2e_browser.py

Exit code 0 when every scenario passes.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
TEST_HISTORY = r"C:\Users\DRE742~1.MAN\AppData\Local\Temp\opencode\e2e_history.db"

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sys.exit("Playwright is required: python -m pip install playwright (Edge is used).")

PASS = []
FAIL = []


def check(name: str, ok: bool, detail: str = ""):
    (PASS if ok else FAIL).append(name)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))


class Server:
    def __init__(self, port: int, env_extra: dict, timeout_seconds: float = 60.0):
        self.port = port
        self.log = []
        env = {
            **os.environ,
            "SOILVERIFY_HOST": "127.0.0.1",
            "SOILVERIFY_PORT": str(port),
            "SOILVERIFY_HISTORY_PATH": TEST_HISTORY,
            **env_extra,
        }
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "web.main:app",
             "--host", "127.0.0.1", "--port", str(port), "--log-level", "info"],
            cwd=str(ROOT), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        threading.Thread(target=self._pump, daemon=True).start()
        self._wait_healthy(timeout_seconds)

    def _pump(self):
        for line in self.proc.stdout:
            self.log.append(line.rstrip())

    def _wait_healthy(self, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError("server exited:\n" + "\n".join(self.log[-20:]))
            try:
                if httpx.get(f"http://127.0.0.1:{self.port}/api/health",
                             timeout=2).status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.4)
        raise RuntimeError("server never became healthy")

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def verify_log(self) -> list:
        return [line for line in self.log if "[VERIFY" in line]


def open_page(browser, port, hang=None):
    context = browser.new_context()
    page = context.new_page()
    page_errors = []
    page.on("pageerror", lambda e: page_errors.append(str(e)))
    page.console_messages = []
    page.on("console", lambda m: page.console_messages.append(
        f"[{m.type}] {m.text}") if "VERIFY" in m.text else None)
    base = f"http://127.0.0.1:{port}"
    page.goto(base, wait_until="networkidle")
    page.wait_for_selector("#val-pH", timeout=20000)
    if hang is not None:
        print(f"      -> page loaded; hanging engine injected = {hang}")
    return context, page, page_errors, base


def create_loader(page):
    for _ in range(40):
        if not page.evaluate("document.getElementById('loader').hidden"):
            return True
        time.sleep(0.2)
    return False


def ui_snapshot(page):
    return {
        "loader_hidden": page.evaluate("document.getElementById('loader').hidden"),
        "verify_disabled": page.evaluate("document.getElementById('verify-btn').disabled"),
        "results_hidden": page.evaluate("document.getElementById('results').hidden"),
        "cancel_btn_hidden": page.evaluate("document.getElementById('cancel-btn').hidden"),
        "banner": page.evaluate("document.getElementById('banner').textContent").strip(),
    }


def scenario_success(browser, port):
    print("\n=== 1. SUCCESS (real engine) ===")
    server = Server(port, {})
    try:
        _, page, page_errors, base = open_page(browser, port)
        page.click("#example-btn")
        time.sleep(1.0)
        page.click("#verify-btn")
        for _ in range(60):
            snap = ui_snapshot(page)
            if snap["loader_hidden"] and not snap["verify_disabled"] and not snap["results_hidden"]:
                break
            time.sleep(0.25)
        snap = ui_snapshot(page)
        verdict = page.evaluate(
            "document.getElementById('status-verdict').textContent")
        rows = page.evaluate(
            "document.getElementById('results-body').children.length")
        check("success: loader cleared", snap["loader_hidden"], str(snap))
        check("success: verify re-enabled", not snap["verify_disabled"])
        check("success: results visible", not snap["results_hidden"])
        check("success: verdict rendered", bool(verdict and verdict != "\u2013"), verdict)
        check("success: result rows", rows > 0, f"{rows} rows")
        check("success: no uncaught page errors", len(page_errors) == 0, "; ".join(page_errors))
        posts = len([m for m in page.console_messages if "POST /api/verify sent" in m])
        check("success: exactly one verify started", posts == 1, f"{posts} started")
        page.context.close()
    finally:
        server.close()


def scenario_cancel(browser, port):
    print("\n=== 2. CANCEL (hanging engine) ===")
    server = Server(port, {"SOILVERIFY_TEST_HANG_SECONDS": "60"})
    try:
        _, page, page_errors, base = open_page(browser, port)
        page.fill("#val-pH", "6.6")
        page.fill("#val-N", "350")
        page.click("#verify-btn")
        check("cancel: loader appeared", create_loader(page))
        spinner_anim = page.evaluate(
            "getComputedStyle(document.querySelector('.spinner')).animationName")
        check("cancel: spinner animating", spinner_anim == "spin",
              f"animationName={spinner_anim}")
        page.click("#loader-cancel-btn")
        start = time.time()
        for _ in range(40):
            snap = ui_snapshot(page)
            if snap["loader_hidden"] and not snap["verify_disabled"]:
                break
            time.sleep(0.2)
        elapsed = time.time() - start
        snap = ui_snapshot(page)
        check("cancel: request aborted in browser",
              any("fetch rejected" in m for m in page.console_messages),
              "; ".join(page.console_messages[-6:]))
        check(f"cancel: loader cleared (in {elapsed:.1f}s)",
              snap["loader_hidden"], str(snap))
        check("cancel: verify re-enabled", not snap["verify_disabled"])
        check("cancel: cancellation banner shown",
              "cancelled" in snap["banner"].lower(), repr(snap["banner"]))
        check("cancel: no verification result rendered",
              snap["results_hidden"])
        check("cancel: no uncaught page errors", len(page_errors) == 0)
        page.context.close()
    finally:
        server.close()
        for line in server.verify_log():
            print("      server:", line)


def scenario_timeout(browser, port):
    print("\n=== 3. TIMEOUT (hanging engine, short deadline) ===")
    server = Server(port, {"SOILVERIFY_TEST_HANG_SECONDS": "60",
                           "SOILVERIFY_VERIFY_TIMEOUT_SECONDS": "0.5"})
    try:
        _, page, page_errors, base = open_page(browser, port)
        page.fill("#val-pH", "6.6")
        page.click("#verify-btn")
        check("timeout: loader appeared", create_loader(page))
        start = time.time()
        for _ in range(80):
            snap = ui_snapshot(page)
            verdict = page.evaluate(
                "document.getElementById('status-verdict').textContent")
            if snap["loader_hidden"] and verdict.strip() == "TIMEOUT":
                break
            time.sleep(0.2)
        elapsed = time.time() - start
        snap = ui_snapshot(page)
        verdict = page.evaluate(
            "document.getElementById('status-verdict').textContent")
        note = page.evaluate(
            "document.getElementById('results-body').textContent")
        check(f"timeout: loader cleared (in {elapsed:.1f}s)",
              snap["loader_hidden"], str(snap))
        check("timeout: verify re-enabled", not snap["verify_disabled"])
        check("timeout: status banner shows TIMEOUT",
              verdict.strip() == "TIMEOUT", repr(verdict))
        check("timeout: operational note rendered",
              bool(re.search(r"Operational\s+outcome", note))
              and "TIMEOUT" in note,
              repr(note))
        check("timeout: no uncaught page errors", len(page_errors) == 0)
        page.context.close()
    finally:
        server.close()
        for line in server.verify_log():
            print("      server:", line)


def scenario_error(browser, port):
    print("\n=== 4. ERROR (engine crash) ===")
    server = Server(port, {"SOILVERIFY_TEST_RAISE_ERROR": "1"})
    try:
        _, page, page_errors, base = open_page(browser, port)
        page.fill("#val-pH", "6.6")
        page.click("#verify-btn")
        for _ in range(40):
            snap = ui_snapshot(page)
            verdict = page.evaluate(
                "document.getElementById('status-verdict').textContent")
            if snap["loader_hidden"] and verdict.strip() == "ERROR":
                break
            time.sleep(0.2)
        snap = ui_snapshot(page)
        verdict = page.evaluate(
            "document.getElementById('status-verdict').textContent")
        check("error: loader cleared", snap["loader_hidden"], str(snap))
        check("error: verify re-enabled", not snap["verify_disabled"])
        check("error: status banner shows ERROR", verdict.strip() == "ERROR",
              repr(verdict))
        check("error: no uncaught page errors", len(page_errors) == 0)
        page.context.close()
    finally:
        server.close()


def scenario_stale(browser, port):
    print("\n=== 5. STALE/RETRY (hang once, then real verify) ===")
    server = Server(port, {"SOILVERIFY_TEST_HANG_SECONDS": "60",
                           "SOILVERIFY_TEST_HANG_ONCE": "1"})
    try:
        _, page, page_errors, base = open_page(browser, port)
        page.fill("#val-pH", "6.6")
        page.fill("#val-N", "350")
        # Verification A (hangs) -> cancel.
        page.click("#verify-btn")
        check("stale: loader appeared (A)", create_loader(page))
        page.click("#loader-cancel-btn")
        for _ in range(40):
            snap = ui_snapshot(page)
            if snap["loader_hidden"] and not snap["verify_disabled"]:
                break
            time.sleep(0.2)
        check("stale: A cancelled, loader cleared", snap["loader_hidden"])
        # Verify B with the real (now no longer hanging) engine.
        page.click("#example-btn")
        time.sleep(0.8)
        page.click("#verify-btn")
        for _ in range(60):
            snap = ui_snapshot(page)
            if snap["loader_hidden"] and not snap["verify_disabled"] and \
               not snap["results_hidden"]:
                break
            time.sleep(0.25)
        verdict = page.evaluate(
            "document.getElementById('status-verdict').textContent")
        res_sample = page.evaluate(
            "document.getElementById('res-sample').textContent")
        check("stale: B completed, loader cleared", snap["loader_hidden"],
              str(snap))
        check("stale: B verify re-enabled", not snap["verify_disabled"])
        check("stale: B result rendered", not snap["results_hidden"])
        check("stale: B sample rendered", res_sample.strip() == "S01",
              repr(res_sample))
        banner_visible = page.evaluate(
            "document.getElementById('banner').hidden === false")
        check("stale: no stale cancellation banner overwrites B",
              not banner_visible, f"banner.hidden={banner_visible}")
        check("stale: no uncaught page errors", len(page_errors) == 0)
        page.context.close()
    finally:
        server.close()


def main():
    if os.path.exists(TEST_HISTORY):
        os.remove(TEST_HISTORY)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        try:
            scenario_success(browser, 8821)
            scenario_cancel(browser, 8822)
            scenario_timeout(browser, 8823)
            scenario_error(browser, 8824)
            scenario_stale(browser, 8825)
        finally:
            browser.close()

    print("\n===== BROWSER E2E SUMMARY =====")
    for name in PASS:
        print(f"  PASS {name}")
    for name in FAIL:
        print(f"  FAIL {name}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())