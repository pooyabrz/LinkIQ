"""Test the GitHub Pages artifact under a repository subpath."""

import json
import subprocess
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

with TemporaryDirectory() as root, sync_playwright() as pw:
    folder = Path(root) / "url-shortener"
    source = Path(root) / "fixture.json"
    source.write_text(
        json.dumps(
            [
                dict(
                    code="setup",
                    title="Guide",
                    destination_url="https://example.org/guide#run-locally",
                )
            ]
        )
    )
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=root)
    ) as server:
        base = f"http://127.0.0.1:{server.server_port}/url-shortener/"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pages.build",
                "--base-url",
                base,
                "--source",
                str(source),
                "--output",
                str(folder),
            ],
            check=True,
        )
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(base)
        page.wait_for_selector(".item")
        for width in (1360, 390):
            page.set_viewport_size({"width": width, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.fill("#search", "setup")
        assert page.locator(".item").count() == 1
        page.click("#add")
        page.fill("[name=title]", "Test guide")
        page.fill("[name=code]", "guide")
        page.fill("[name=destination_url]", "https://example.org/guide")
        page.click("dialog .primary")
        page.wait_for_selector("#changes")
        with page.expect_download() as info:
            page.click("#download")
        assert json.loads(info.value.path().read_text())[0]["code"] == "guide"
        page.route(
            "https://example.org/**",
            lambda route: route.fulfill(
                status=200, content_type="text/html", body="<p>Source</p>"
            ),
        )
        page.goto(base + "setup/?target=https://example.org")
        page.wait_for_url("https://example.org/guide#run-locally")
        assert not errors, errors
        browser.close()
        server.shutdown()
