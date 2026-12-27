import json
import re
import secrets
from datetime import timedelta
from types import SimpleNamespace
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from redis import RedisError
from sqlalchemy.orm import load_only

from app.core.config import settings
from app.core.security import (
    DB,
    SessionUser,
    cache,
    cookie,
    digest,
    issue,
    limit,
    matches,
    source,
)
from app.models.url import URL, Credential, Report, now
from app.services.analytics import signals
from app.services.events import backlog, metrics, record
from app.services.url_service import choose, destination

router = APIRouter(tags=["Public"])
redirects = APIRouter(tags=["Redirects"])


class Unlock(BaseModel):
    password: str = Field(max_length=128)


class Abuse(BaseModel):
    code: str = Field(pattern="^[a-zA-Z0-9_-]{3,64}$")
    reason: str = Field(min_length=4, max_length=1000)


class Decision(BaseModel):
    action: Literal["block", "allow", "dismiss"]
    reason: str = Field(min_length=4, max_length=500)


@router.post("/reports", status_code=202)
def report(data: Abuse, request: Request, db: DB):
    limit("report", source(request), 10)
    link = db.query(URL).filter_by(short_code=data.code).first()
    if link and link.state != "deleted":
        db.add(Report(link=link.id, reason=data.reason))
        db.commit()
    return {"message": "Thanks. Your report has been received."}


def moderator(user: SessionUser):
    if user.email != settings.MODERATOR_EMAIL.lower():
        raise HTTPException(403, "Moderator access required")


@router.get("/moderation/reports")
def reports(user: SessionUser, db: DB):
    moderator(user)
    return [
        dict(
            id=r.id,
            code=l.short_code,
            url=l.original_url,
            reason=r.reason,
            resolution=r.resolution,
            status=l.status,
            risk=l.risk,
        )
        for r, l in db.query(Report, URL)
        .join(URL)
        .order_by(Report.id.desc())
        .limit(200)
    ]


@router.patch("/moderation/reports/{report_id}")
def decide(report_id: int, data: Decision, user: SessionUser, db: DB):
    moderator(user)
    report = (
        db.query(Report)
        .filter_by(id=report_id, resolution=None)
        .with_for_update()
        .first()
    )
    if not report:
        raise HTTPException(404, "Open report not found")
    report.moderator = user.id
    report.resolution = f"{data.action} • {now().isoformat()} • {data.reason}"
    if data.action != "dismiss":
        db.get(URL, report.link).blocked = data.action == "block"
    db.commit()
    return {"status": "success"}


@router.get("/metrics")
def telemetry(user: SessionUser, db: DB):
    moderator(user)
    return Response(
        "".join(
            f"linkiq_{name}_total {value}\n" for name, value in metrics.copy().items()
        )
        + "".join(f"linkiq_queue_{key} {val}\n" for key, val in backlog(db).items()),
        media_type="text/plain",
    )


def guard(db, code):
    if not re.fullmatch("[a-zA-Z0-9_-]{3,64}", code):
        raise HTTPException(404, "Link not found")
    query = db.query(URL).filter_by(short_code=code)
    if cache:
        query = query.options(
            load_only(
                URL.owner,
                URL.revision,
                URL.password,
                URL.expires_at,
                URL.is_expired,
                URL.state,
                URL.blocked,
            )
        )
    link = query.first()
    if not link:
        raise HTTPException(404, "Link not found")
    if link.status == "blocked":
        raise HTTPException(403, "This link has been blocked")
    if link.status != "active":
        raise HTTPException(410, "This link has expired or is inactive")
    return link


def grant(link):
    return f"unlock-{link.id}-{link.revision}"


@router.post("/u/{code}/unlock")
def unlock(code: str, data: Unlock, request: Request, response: Response, db: DB):
    limit("unlock", source(request), 10)
    link = guard(db, code)
    if not link.password or not matches(link.password, data.password):
        raise HTTPException(403, "Incorrect password")
    name = grant(link)
    token = issue(db, SimpleNamespace(id=link.owner), name, timedelta(minutes=10))
    db.commit()
    cookie(response, name, token, 600)
    return {"status": "success"}


def routing(db, link):
    if not cache:
        return link
    key = f"route:{link.id}:{link.revision}"
    try:
        raw = cache.get(key)
        if raw:
            metrics["hits"] += 1
            return SimpleNamespace(**json.loads(raw))
        metrics["misses"] += 1
    except RedisError:
        metrics["cache_errors"] += 1
    row = (
        db.query(URL.id, URL.revision, URL.rules, URL.variants, URL.original_url)
        .filter_by(id=link.id, revision=link.revision)
        .first()
    )
    if not row:
        raise HTTPException(503, "Link just changed. Please retry.")
    try:
        cache.setex(key, 60, json.dumps(dict(row._mapping)))
    except RedisError:
        metrics["cache_errors"] += 1
    return row


@redirects.get("/{code}", status_code=302)
@redirects.head("/{code}", include_in_schema=False)
@redirects.get("/api/v1/u/{code}", status_code=302)
@redirects.head("/api/v1/u/{code}", include_in_schema=False)
def resolve(code: str, request: Request, db: DB, tasks: BackgroundTasks):
    limit("redirect", source(request), settings.REDIRECT_LIMIT)
    link = guard(db, code)
    name = grant(link)
    if (
        link.password
        and not db.query(Credential.id)
        .filter_by(kind=name, digest=digest(request.cookies.get(name, "")))
        .filter(Credential.expires_at > now())
        .first()
    ):
        raise HTTPException(401, "This link needs a password")
    info = signals(request)
    config = routing(db, link)
    token = None
    if settings.ASSIGNMENT_SECRET and config.variants:
        token = request.cookies.get("assignment") or secrets.token_urlsafe(20)
    at = now()
    url, route, track = choose(config, info, token, at)
    event_id = str(uuid4())
    if track and settings.ANALYTICS and request.method == "GET" and not info["bot"]:
        target, sep, fragment = url.partition("#")
        url = (
            target
            + ("&" if "?" in target else "?")
            + "liq_event="
            + event_id
            + sep
            + fragment
        )
    try:
        destination(url)
    except ValueError:
        raise HTTPException(403, "This destination is unavailable")
    response = RedirectResponse(url, status_code=302)
    if request.method == "GET":
        if token:
            cookie(response, "assignment", token, 604800)
        if settings.ANALYTICS:
            tasks.add_task(record, link.id, at, dict(**info, route=route), event_id)
    return response
