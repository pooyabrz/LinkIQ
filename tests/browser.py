"""Run with python tests/browser.py after installing Playwright and Chrome."""

import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

origin = "http://127.0.0.1:18763"
with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
    env = dict(
        os.environ,
        DATABASE_URL=f"sqlite:///{folder}/browser.db",
        BASE_URL=origin,
        SMTP_HOST="",
        REDIS_URL="",
        EVENT_WORKER="false",
        ANALYTICS="true",
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
    )
    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--port",
            "18763",
            "--no-access-log",
        ],
        env=env,
    )
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(origin + "/health").close()
                break
            except OSError:
                time.sleep(0.1)
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1360, "height": 900})
        page.set_default_timeout(4000)
        page.on("pageerror", lambda exc: print("Browser error", exc))
        page.goto(origin)
        page.wait_for_selector(".hero")

        def capture(name):
            if os.getenv("SCREENSHOTS"):
                page.screenshot(
                    path=str(Path(os.environ["SCREENSHOTS"]) / f"{name}.png")
                )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

        capture("home")
        page.set_viewport_size({"width": 390, "height": 844})
        capture("mobile")
        page.fill(".quick input", "https://example.org/test")
        page.click(".quick button")
        page.fill("[name=email]", "test@example.org")
        page.fill("[name=password]", "a good long phrase")
        page.click("dialog .primary")
        page.fill("[name=custom_alias]", "Hello")
        page.click("dialog .primary")
        page.wait_for_selector(".qr")
        page.click("[data-action=close]")
        capture("links-mobile")
        page.set_viewport_size({"width": 1360, "height": 850})
        capture("links")
        assert page.request.get(origin + "/Hello", max_redirects=0).status == 302
        page.click("[data-action=more]")
        page.click("[data-action=toggle]")
        page.locator(".item .pill", has_text="paused").wait_for()
        assert page.request.get(origin + "/Hello").status == 410
        page.click("[data-action=stats]")
        page.wait_for_selector(".bars")
        capture("analytics")
        page.click('a[href="#links"]')
        page.click("[data-action=more]")
        page.click("[data-action=toggle]")
        page.locator(".item .pill", has_text="active").wait_for()
        page.click("[data-action=edit]")
        page.click("summary")
        page.fill("[name=password]", "protected secret")
        page.click("dialog .primary")
        page.wait_for_selector("dialog", state="hidden")
        page.goto(origin + "/Hello")
        page.fill("[type=password]", "protected secret")

        def intercept(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 302
            assert response.headers["location"] == "https://example.org/test"
            route.fulfill(
                status=200, content_type="text/html", body="<p>Target reached</p>"
            )

        page.route(origin + "/Hello", intercept)
        page.click("button.primary")
        page.get_by_text("Target reached").wait_for()
        browser.close()
    finally:
        server.terminate()
        server.wait()
