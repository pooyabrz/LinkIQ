"""Smoke-test an isolated local Compose deployment with a throwaway account."""

import secrets
import time
import httpx

with httpx.Client(base_url="http://localhost:8000", headers={"X-LinkIQ": "1"}) as c:
    api = "/api/v1"
    email = f"{secrets.token_hex(8)}@example.org"
    c.post(
        api + "/auth/register",
        json=dict(email=email, password=secrets.token_urlsafe(24)),
    ).raise_for_status()
    link = (
        c.post(api + "/urls", json={"original_url": "https://example.org/stack"})
        .raise_for_status()
        .json()["data"]
    )
    path = "/" + link["code"]
    for _ in range(2):
        assert c.get(path).headers["location"] == "https://example.org/stack"
    for _ in range(30):
        if c.get(api + "/analytics").raise_for_status().json()["total"] == 2:
            break
        time.sleep(1)
    else:
        raise AssertionError("Queue did not drain")
    c.patch(api + "/urls" + path, json={"status": "paused"}).raise_for_status()
    assert c.get(path).status_code == 410
    c.delete(api + "/urls" + path).raise_for_status()
