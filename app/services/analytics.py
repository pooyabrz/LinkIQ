import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.security import DB, Account, digest, limit
from app.models.url import URL, Bucket, Conversion, Event, now, utc
from app.repositories.url_repository import URLRepository
from app.routers.url_router import csv_file
from app.services.events import backlog, metrics

router = APIRouter(tags=["Analytics"])


def signals(request):
    ua = request.headers.get("user-agent", "").lower()
    device = (
        "Tablet"
        if "ipad" in ua or "tablet" in ua
        else "Mobile"
        if "mobile" in ua or "android" in ua
        else "Desktop"
        if ua
        else "Unknown"
    )
    browser = next(
        (
            name
            for term, name in [
                ("edg/", "Edge"),
                ("firefox", "Firefox"),
                ("chrome", "Chrome"),
                ("safari", "Safari"),
            ]
            if term in ua
        ),
        "Unknown",
    )
    try:
        ref = urlsplit(request.headers.get("referer", ""))
        host = ref.hostname if ref.scheme in ("http", "https") else None
        if not host or not re.fullmatch("[a-z0-9.-]{1,253}", host):
            host = "Unknown"
    except ValueError:
        host = "Unknown"
    country = "Unknown"
    if (
        settings.COUNTRY_PROXY
        and request.client
        and request.client.host == settings.COUNTRY_PROXY
    ):
        code = request.headers.get("x-country", "")
        if re.fullmatch("[A-Z]{2}", code):
            country = code
    return dict(
        device=device,
        browser=browser,
        country=country,
        referrer=host,
        bot=bool(re.search("bot|crawler|spider|healthcheck|preview|uptime", ua)),
    )


@router.get("/analytics")
@router.get("/links/{link_id}/analytics")
def analytics(
    user: Account,
    db: DB,
    link_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
    export: bool = False,
):
    end = end or now().date() + timedelta(days=1)
    start = start or end - timedelta(days=30)
    days = (end - start).days
    if not 1 <= days <= 366:
        raise HTTPException(422, "Choose a range of 1 to 366 days")
    if link_id is not None:
        URLRepository(db, user.id).owned(id=link_id)
    if export:
        limit("export", user.id, 10)
    hourly = days == 1
    base = datetime.combine(start, datetime.min.time(), UTC)
    timeline = {
        (
            base + timedelta(hours=i) if hourly else start + timedelta(days=i)
        ).isoformat(): 0
        for i in range(24 if hourly else days)
    }
    breakdown = {
        field: Counter()
        for field in ["device", "browser", "country", "referrer", "route"]
    }
    query = (
        db.query(Bucket)
        .join(URL)
        .filter(
            URL.owner == user.id,
            Bucket.hour >= base,
            Bucket.hour < base + timedelta(days=days),
        )
    )
    if link_id is not None:
        query = query.filter(Bucket.link == link_id)
    bots = 0
    for b in query.yield_per(500):
        if b.bot:
            bots += b.clicks
            continue
        timeline[(utc(b.hour) if hourly else b.hour.date()).isoformat()] += b.clicks
        for field in breakdown:
            breakdown[field][getattr(b, field)] += b.clicks
    if export:
        return csv_file("analytics", [["UTC", "Clicks"], *timeline.items()])
    conversions = (
        db.query(Conversion.route, func.count(Conversion.id))
        .join(URL)
        .filter(
            URL.owner == user.id,
            Conversion.at >= base,
            Conversion.at < base + timedelta(days=days),
        )
    )
    if link_id is not None:
        conversions = conversions.filter(Conversion.link == link_id)
    counts = dict(conversions.group_by(Conversion.route).all())
    experiments = [
        dict(
            route=route,
            exposures=n,
            conversions=counts.get(route, 0),
            rate=counts.get(route, 0) / n,
        )
        for route, n in breakdown["route"].items()
        if " variant " in route
    ]
    active = URLRepository(db, user.id).search(status="active").order_by(None).count()
    return dict(
        active=active,
        experiments=experiments,
        queue=backlog(db),
        total=sum(timeline.values()),
        bots=bots,
        timeline=timeline,
        breakdown={k: dict(v.most_common(30)) for k, v in breakdown.items()},
        updated=now(),
        dropped=metrics["dropped"],
        enabled=settings.ANALYTICS,
    )


class ConversionInput(BaseModel):
    event_id: str = Field(max_length=64)
    conversion_id: str = Field(min_length=1, max_length=128)


@router.post("/conversions", status_code=201)
def conversion(data: ConversionInput, request: Request, user: Account, db: DB):
    if request.state.credential.kind != "key":
        raise HTTPException(403, "Use a server API key")
    limit("conversion", user.id, 600)
    event = (
        db.query(Event)
        .join(URL)
        .filter(URL.owner == user.id, Event.id == data.event_id)
        .first()
    )
    if (
        not event
        or event.dimensions["bot"]
        or " variant " not in event.dimensions["route"]
    ):
        raise HTTPException(404, "Exposure unavailable")
    if utc(event.at) < now() - timedelta(days=settings.ATTRIBUTION_DAYS):
        raise HTTPException(410, "Attribution window closed")
    db.add(
        Conversion(
            id=digest(f"{user.id}:{data.conversion_id}"),
            event=event.id,
            link=event.link,
            at=event.at,
            route=event.dimensions["route"],
        )
    )
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Conversion already recorded")
    return {"status": "success"}
