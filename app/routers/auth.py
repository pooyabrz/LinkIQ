import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.security import (
    DB,
    Account,
    SessionUser,
    cookie,
    digest,
    hasher,
    issue,
    limit,
    matches,
    source,
)
from app.models.url import Credential, User, now, utc

router = APIRouter(tags=["Accounts"])
dummy = hasher.hash("dummy password for timing")


class Email(BaseModel):
    email: EmailStr


class Login(Email):
    password: str = Field(max_length=256)


class Token(BaseModel):
    token: str = Field(max_length=128)


class Reset(Token):
    password: str = Field(max_length=256)


class Key(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    scopes: list[Literal["read", "write"]] = Field(min_length=1, max_length=2)
    days: int = Field(default=90, ge=1, le=365)


def password_hash(password):
    if (
        len(password.strip()) < 12
        or len(set(password.lower())) < 6
        or any(
            common in password.lower()
            for common in ("password", "123456", "qwerty", "letmein", "iloveyou")
        )
    ):
        raise HTTPException(
            422, "Use at least 12 characters and avoid common passwords"
        )
    return hasher.hash(password)


def send(email, kind, token):
    message = EmailMessage()
    message["From"] = settings.MAIL_FROM
    message["To"] = email
    message["Subject"] = (
        "Verify your LinkIQ email" if kind == "verify" else "Reset your LinkIQ password"
    )
    message.set_content(
        f"Open this link within 30 minutes: {settings.BASE_URL}/#{kind}/{token}"
    )
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if settings.SMTP_USER:
            smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        smtp.send_message(message)


def lookup(request, data, db):
    email = data.email.lower()
    limit("auth", source(request), settings.AUTH_LIMIT)
    limit("email", email, settings.AUTH_LIMIT)
    return db.query(User).filter_by(email=email).first()


def profile(user):
    return dict(
        email=user.email,
        moderator=user.email == settings.MODERATOR_EMAIL.lower(),
        ttl=settings.APP_TTL_MINUTES,
    )


def start(db, user, response):
    token = issue(db, user, "session", timedelta(days=7))
    db.commit()
    cookie(response, "session", token, 604800)
    return profile(user)


@router.post("/auth/register", status_code=201)
def register(
    data: Login, request: Request, response: Response, db: DB, tasks: BackgroundTasks
):
    local = settings.local and not settings.SMTP_HOST
    if not local and not (settings.ALLOW_SIGNUP and settings.SMTP_HOST):
        raise HTTPException(403, "Registration is disabled")
    existing = lookup(request, data, db)
    password = password_hash(data.password)
    if existing:
        raise HTTPException(
            409, "Email already registered. Sign in or reset your password."
        )
    user = User(email=data.email.lower(), password=password, verified=local)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "Email already registered")
    if local:
        return start(db, user, response)
    token = issue(db, user, "verify", timedelta(minutes=30))
    db.commit()
    tasks.add_task(send, user.email, "verify", token)
    return {"message": "Check your email to verify your account."}


@router.post("/auth/login")
def login(data: Login, request: Request, response: Response, db: DB):
    user = lookup(request, data, db)
    if (
        not matches(user.password if user else dummy, data.password)
        or not user
        or not user.verified
    ):
        raise HTTPException(401, "Invalid credentials or unverified account")
    return start(db, user, response)


@router.get("/me")
def me(user: Account):
    return profile(user)


@router.post("/auth/logout")
def logout(user: SessionUser, request: Request, response: Response, db: DB):
    db.delete(request.state.credential)
    db.commit()
    response.delete_cookie("session")
    return {"status": "success"}


@router.post("/auth/refresh")
def refresh(user: SessionUser, request: Request, response: Response, db: DB):
    db.delete(request.state.credential)
    return start(db, user, response)


@router.post("/auth/password-reset/request")
def request_reset(data: Email, request: Request, db: DB, tasks: BackgroundTasks):
    user = lookup(request, data, db)
    if not settings.SMTP_HOST:
        raise HTTPException(503, "Configure SMTP to send reset emails")
    if user:
        token = issue(db, user, "reset", timedelta(minutes=30))
        db.commit()
        tasks.add_task(send, user.email, "reset", token)
    return {"message": "If the account exists, check your email for a reset link."}


def consume(db, kind, token):
    cred = (
        db.query(Credential)
        .filter_by(digest=digest(token), kind=kind)
        .with_for_update()
        .first()
    )
    if not cred or utc(cred.expires_at) <= now():
        raise HTTPException(400, "Expired or invalid token")
    user = db.get(User, cred.owner)
    user.verified = True
    db.query(Credential).filter(
        Credential.owner == user.id, Credential.kind != "key"
    ).delete()
    return user


@router.post("/auth/verify")
def verify(data: Token, db: DB, response: Response):
    return start(db, consume(db, "verify", data.token), response)


@router.post("/auth/password-reset/confirm")
def reset(data: Reset, db: DB):
    user = consume(db, "reset", data.token)
    user.password = password_hash(data.password)
    db.commit()
    return {"message": "Password changed. Sign in to continue."}


@router.get("/api-keys")
def keys(user: SessionUser, db: DB):
    return [
        dict(
            id=k.id,
            name=k.name,
            scopes=k.scopes,
            expires_at=utc(k.expires_at),
            last_used=utc(k.last_used),
        )
        for k in db.query(Credential).filter_by(owner=user.id, kind="key")
    ]


@router.post("/api-keys", status_code=201)
def create_key(data: Key, user: SessionUser, db: DB):
    token = issue(
        db, user, "key", timedelta(days=data.days), name=data.name, scopes=data.scopes
    )
    db.commit()
    return {"key": token}


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke(key_id: int, user: SessionUser, db: DB):
    if (
        not db.query(Credential)
        .filter_by(id=key_id, owner=user.id, kind="key")
        .delete()
    ):
        raise HTTPException(404, "Key not found")
    db.commit()
