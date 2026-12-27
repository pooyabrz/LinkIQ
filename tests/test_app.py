import os
import tempfile
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL=f"sqlite:///{Path(tmp.name) / 'test.db'}",
    BASE_URL="http://localhost:8000",
    SMTP_HOST="",
    REDIS_URL="",
    MODERATOR_EMAIL="admin@example.com",
    ASSIGNMENT_SECRET="test",
)
from app.commands.cleanup import cleanup
from app.core.db import SessionLocal, engine
from app.core.security import windows
from app.main import app
from app.models.url import URL, Base, now

api = "/api/v1"
url = "https://example.com/a?x=1&y=2#part"
body = {
    "original_url": url,
    "custom_alias": "Try_me",
    "tags": ["News"],
    "expires_at": None,
}


def client(email=None):
    c = TestClient(
        app,
        base_url="http://localhost:8000",
        headers={"X-LinkIQ": "1"},
        follow_redirects=False,
    )
    if email:
        r = c.post(
            api + "/auth/register",
            json={"email": email, "password": "One long phrase!"},
        )
        assert r.status_code == 201, r.text
    return c


@pytest.fixture
def user():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    windows.clear()
    return client("me@example.com")


def create(c, **kw):
    r = c.post(api + "/urls", json=body | kw)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def test_cycle(user):
    link = create(user)
    assert user.post(api + "/urls", json=body).status_code == 409
    assert user.get(api + "/urls?tag=news&q=try").json()["total"] == 1
    assert user.head("/Try_me").status_code == 302
    assert (
        user.get(
            "/Try_me?q=bad", headers={"referer": "https://ref.example.org/a?private"}
        ).headers["location"]
        == url
    )
    user.get(api + "/u/Try_me", headers={"user-agent": "Googlebot"})
    stats = user.get(api + "/analytics").json()
    assert stats["total"] == stats["bots"] == 1, stats
    assert stats["breakdown"]["referrer"] == {"ref.example.org": 1}
    assert "<svg" in user.get(f"{api}/links/{link['id']}/qr").text
    path = api + "/urls/Try_me"
    assert user.patch(path, json={"status": "paused"}).status_code == 200
    assert user.get("/Try_me").status_code == 410
    assert (
        user.patch(path, json={"status": "active", "title": "=bad"}).status_code == 200
    )
    assert "'=bad" in user.get(api + "/exports/links").text
    assert user.delete(path).status_code == 200
    assert user.get("/Try_me").status_code == 410
    assert user.post(api + "/urls", json=body).status_code == 409


def test_isolation(user):
    link = create(user)
    other = client("other@example.org")
    for path in [
        "/urls/Try_me",
        "/urls/Try_me/info",
        f"/links/{link['id']}/qr",
        f"/links/{link['id']}/analytics",
    ]:
        assert other.get(api + path).status_code == 404
    assert other.delete(api + "/urls/Try_me").status_code == 404
    assert other.get(api + "/urls").json()["total"] == 0
    assert client().get(api + "/urls").status_code == 401
    assert (
        other.post(
            api + "/urls", json=body, headers={"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert user.get(api + "/moderation/reports").status_code == 403


def test_keys(user):
    key = user.post(
        api + "/api-keys", json={"name": "read", "scopes": ["read"]}
    ).json()["key"]
    c = client()
    c.headers["Authorization"] = "Bearer " + key
    assert c.get(api + "/urls").status_code == 200
    assert c.post(api + "/urls", json=body).status_code == 403
    assert c.get(api + "/api-keys").status_code == 403
    ident = user.get(api + "/api-keys").json()[0]["id"]
    assert user.delete(f"{api}/api-keys/{ident}").status_code == 204
    assert c.get(api + "/urls").status_code == 401
    assert user.post(api + "/auth/logout", json={}).status_code == 200
    assert user.get(api + "/me").status_code == 401


def test_validation(user):
    for target in [
        "file:///a",
        "https://user@site.com",
        "http://127.1",
        "https://localhost",
        "http://10.0.0.1",
        "http://[::1]",
        "http://a.co\\@b.com",
        "http://example.com:99999",
        url + "a" * 4096,
    ]:
        assert (
            user.post(api + "/urls", json={"destination_url": target}).status_code
            == 422
        ), target
    assert (
        user.post(api + "/urls", json=body | {"custom_alias": "api"}).status_code == 409
    )
    assert len(create(user, custom_alias=None)["code"]) == 7


def test_unlock_rules_block(user):
    create(
        user,
        password="long enough",
        rules=[dict(device="Mobile", destination_url="https://example.org/mobile")],
    )
    assert user.get("/Try_me").status_code == 401
    assert (
        user.post(
            api + "/u/Try_me/unlock", json={"password": "long enough"}
        ).status_code
        == 200
    )
    assert (
        user.get("/Try_me", headers={"User-Agent": "Mobile"})
        .headers["location"]
        .endswith("/mobile")
    )
    user.post(api + "/reports", json={"code": "Try_me", "reason": "review please"})
    mod = client("admin@example.com")
    assert (
        mod.patch(
            api + "/moderation/reports/1",
            json={"action": "block", "reason": "manual review"},
        ).status_code
        == 200
    )
    user.patch(api + "/urls/Try_me", json={"status": "active"})
    assert user.get("/Try_me").status_code == 403


def test_cleanup(user):
    create(user)
    with SessionLocal.begin() as db:
        db.query(URL).first().expires_at = now() - timedelta(seconds=1)
    assert user.get("/Try_me").status_code == 410
    assert cleanup(True)["expired"] == cleanup()["expired"] == 1
    assert cleanup()["expired"] == 0
    assert user.get("/Try_me").status_code == 410


def test_bulk(user):
    def post(rows):
        return user.post(
            api + "/links/bulk", json=rows, headers={"Idempotency-Key": "same"}
        )

    rows = [body, {"original_url": "no"}]
    result = post(rows)
    assert [r["status"] for r in result.json()["data"]] == [201, 422]
    assert post(rows).json() == result.json()
    assert post([body]).status_code == 409


def test_queue_and_conversion(user, monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    from app.core.config import settings
    from app.models.url import Event
    from app.services.events import consume, record

    monkeypatch.setattr(settings, "EVENT_WORKER", True)
    variants = [
        dict(name=v, destination_url=url + v, weight=50, track_conversions=True)
        for v in ("A", "B")
    ]
    create(user, variants=variants)
    first = urlsplit(user.get("/Try_me").headers["location"])
    second = urlsplit(user.get("/Try_me").headers["location"])
    assert first.fragment == second.fragment
    event = parse_qs(first.query)["liq_event"][0]
    assert user.get(api + "/analytics").json()["queue"]["depth"] == 2
    assert consume() == 2
    with SessionLocal() as db:
        e = db.get(Event, event)
        record(e.link, e.at, e.dimensions, event)
    assert consume() == 1
    key = user.post(
        api + "/api-keys", json={"name": "server", "scopes": ["write"]}
    ).json()["key"]
    headers = {"Authorization": "Bearer " + key}
    data = dict(conversion_id="sale-123", event_id=event)
    for expected in (201, 409):
        r = user.post(api + "/conversions", headers=headers, json=data)
        assert r.status_code == expected, r.text
    result = user.get(api + "/analytics").json()
    assert result["total"] == 2
    assert result["experiments"][0]["rate"] == 0.5


def test_cache_and_collisions(user, monkeypatch):
    from app.routers import public
    from app.services.url_service import ShortCodeGenerator

    class Cache(dict):
        def setex(self, key, ttl, value):
            self[key] = value

    monkeypatch.setattr(public, "cache", Cache())
    create(user)
    codes = iter(["Try_me", "abcdefg"])
    monkeypatch.setattr(ShortCodeGenerator, "generate_random_code", lambda: next(codes))
    assert create(user, custom_alias=None)["code"] == "abcdefg"
    for _ in range(2):
        assert user.get("/Try_me").headers["location"] == url
    user.patch(
        api + "/urls/Try_me", json={"destination_url": "https://example.org/edit"}
    )
    assert user.get("/Try_me").headers["location"].endswith("/edit")
    user.patch(api + "/urls/Try_me", json={"password": "not public"})
    assert user.get("/Try_me").status_code == 401


def test_reset_and_limit(user, monkeypatch):
    from app.core.config import settings
    from app.routers import auth

    monkeypatch.setattr(settings, "SMTP_HOST", "test")
    sent = []
    monkeypatch.setattr(auth, "send", lambda email, kind, token: sent.append(token))
    path = api + "/auth/password-reset/"
    assert (
        user.post(path + "request", json={"email": "me@example.com"}).status_code == 200
    )
    payload = dict(token=sent[0], password="A brand new phrase")
    assert user.post(path + "confirm", json=payload).status_code == 200
    assert user.get(api + "/me").status_code == 401
    assert user.post(path + "confirm", json=payload).status_code == 400
    monkeypatch.setattr(settings, "AUTH_LIMIT", 1)
    r = user.post(
        api + "/auth/login", json={"email": "me@example.com", "password": "nope"}
    )
    assert r.status_code == 429 and r.headers["retry-after"]


def test_migration(tmp_path, monkeypatch):
    from argparse import Namespace

    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session

    from alembic import command
    from app.core.config import settings

    uri = f"sqlite:///{tmp_path / 'legacy.db'}"
    monkeypatch.setattr(settings, "DATABASE_URL", uri)
    legacy = create_engine(uri)
    with legacy.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE urls (id INTEGER PRIMARY KEY, short_code VARCHAR(10) UNIQUE NOT NULL, original_url VARCHAR NOT NULL, created_at DATETIME, is_expired BOOLEAN)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO urls VALUES(1,'AbC123','https://example.org',CURRENT_TIMESTAMP,0)"
            )
        )
    config = Config("alembic.ini")
    with pytest.raises(RuntimeError, match="legacy_ttl"):
        command.upgrade(config, "head")
    config.cmd_opts = Namespace(x=["legacy_ttl=reviewed"])
    command.upgrade(config, "head")
    with Session(legacy) as session:
        link = session.get(URL, 1)
        assert (
            link.status == "active"
            and link.short_code == "AbC123"
            and link.owner is None
        )
        assert link.expires_at - link.created_at == timedelta(
            minutes=settings.APP_TTL_MINUTES
        )


def test_shadow_model(tmp_path, monkeypatch):
    import json

    from app.commands.train import train
    from app.core.config import settings
    from app.services.risk import assess

    rows = [
        dict(
            split=split,
            label=label,
            domain_group=split,
            url=f"https://{split}.example.org/{path}",
        )
        for split in ("train", "test")
        for label, path in enumerate(("home", "verify-account"))
    ]
    model = train(rows)
    path = tmp_path / "model.json"
    path.write_text(json.dumps(model))
    monkeypatch.setattr(settings, "RISK_MODEL", str(path))
    assert (
        assess([rows[1]["url"]])["shadow_score"]
        > assess([rows[0]["url"]])["shadow_score"]
    )
    with pytest.raises(ValueError):
        train([*rows, dict(rows[0], split="test")])


def test_concurrent_alias(user):
    from concurrent.futures import ThreadPoolExecutor

    def attempt(_):
        c = client()
        c.cookies.update(user.cookies)
        return c.post(api + "/urls", json=body).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(attempt, range(4))) == [201, 409, 409, 409]


def test_schedule_boundaries(user):
    from app.services.url_service import choose

    at = now()
    create(
        user,
        rules=[
            dict(
                start=at.isoformat(),
                end=(at + timedelta(seconds=2)).isoformat(),
                destination_url="https://example.org/first",
            ),
            dict(destination_url="https://example.org/second"),
        ],
    )
    with SessionLocal() as db:
        link = db.query(URL).first()
        assert choose(link, {}, None, at)[0].endswith("first")
        assert choose(link, {}, None, at + timedelta(seconds=2))[0].endswith("second")


def test_suspicious_review(user):
    create(user, original_url="https://example.org/verify-account")
    assert user.get("/Try_me").status_code == 302
    mod = client("admin@example.com")
    assert (
        mod.get(api + "/moderation/reports").json()[0]["risk"]["status"] == "suspicious"
    )


def test_verification(user, monkeypatch):
    from app.core.config import settings
    from app.routers import auth

    monkeypatch.setattr(settings, "SMTP_HOST", "test")
    monkeypatch.setattr(settings, "ALLOW_SIGNUP", True)
    sent = []
    monkeypatch.setattr(auth, "send", lambda email, kind, token: sent.append(token))
    c = client("another@example.org")
    assert c.get(api + "/me").status_code == 401
    assert c.post(api + "/auth/verify", json={"token": sent[0]}).status_code == 200
    assert c.post(api + "/auth/verify", json={"token": sent[0]}).status_code == 400
    assert c.post(api + "/auth/refresh", json={}).status_code == 200
    assert c.get(api + "/me").status_code == 200
