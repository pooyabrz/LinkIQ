import hashlib
import secrets
import threading
import time
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from redis import Redis, RedisError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models.url import Credential, User, now, utc

DB = Annotated[Session, Depends(get_db)]
hasher = PasswordHasher()
cache = (
    Redis.from_url(
        settings.REDIS_URL,
        socket_timeout=0.1,
        socket_connect_timeout=0.1,
        decode_responses=True,
    )
    if settings.REDIS_URL
    else None
)
lock = threading.Lock()
windows = {}


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def matches(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def limit(category, identity, maximum):
    minute = int(time.time()) // 60
    key = f"limit:{minute}:{category}:{digest(str(identity))}"
    count = None
    if cache:
        try:
            count = cache.pipeline().incr(key).expire(key, 65).execute()[0]
        except RedisError:
            pass
    if count is None:
        with lock:
            if minute not in windows:
                windows.clear()
                windows[minute] = {}
            current = windows[minute]
            current[key] = count = current.get(key, 0) + 1
    if count > maximum:
        raise HTTPException(
            429, "Please try again in a minute", headers={"Retry-After": "60"}
        )


def source(request: Request):
    return request.client.host if request.client else "unknown"


def issue(db, user, kind, lifetime, **kw):
    token = secrets.token_urlsafe(32)
    db.add(
        Credential(
            owner=user.id,
            kind=kind,
            digest=digest(token),
            expires_at=now() + lifetime,
            **kw,
        )
    )
    return token


def cookie(response, name, value, seconds):
    response.set_cookie(
        name,
        value,
        max_age=seconds,
        secure=settings.BASE_URL.startswith("https:"),
        httponly=True,
        samesite="lax",
    )


def authenticate(request: Request, db: DB):
    auth = request.headers.get("authorization")
    if auth and not auth.startswith("Bearer "):
        raise HTTPException(401, "Use a Bearer key")
    token = auth.removeprefix("Bearer ") if auth else request.cookies.get("session", "")
    kind = "key" if auth else "session"
    cred = db.query(Credential).filter_by(kind=kind, digest=digest(token)).first()
    if not cred or utc(cred.expires_at) <= now():
        raise HTTPException(401, "Sign in to continue")
    if auth:
        scope = "read" if request.method == "GET" else "write"
        if scope not in cred.scopes:
            raise HTTPException(403, "Missing key scope")
        if not cred.last_used or utc(cred.last_used) < now() - timedelta(minutes=1):
            cred.last_used = now()
            db.commit()
    request.state.credential = cred
    return db.get(User, cred.owner)


Account = Annotated[User, Depends(authenticate)]


def session_user(request: Request, user: Account):
    if request.state.credential.kind != "session":
        raise HTTPException(403, "Browser session required")
    return user


SessionUser = Annotated[User, Depends(session_user)]
