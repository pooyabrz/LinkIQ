import csv
import io
import json
from datetime import timedelta
from typing import Literal

import qrcode
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, ValidationError
from qrcode.image.svg import SvgPathImage
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.security import DB, Account, digest, limit, source
from app.models.url import URL, Receipt, Report, now, utc
from app.repositories.url_repository import URLRepository
from app.services.url_service import Create, Edit, apply, serialize

router = APIRouter(tags=["Links"])


def throttle(request, user):
    for name, key in [
        ("account", user.id),
        ("credential", request.state.credential.id),
        ("ip", source(request)),
    ]:
        limit("create:" + name, key, settings.CREATE_LIMIT)


def flag(db, link):
    if link.risk.get("status") == "suspicious":
        db.add(
            Report(
                link=link.id,
                reason="Automated review • " + ", ".join(link.risk["reasons"]),
            )
        )


def create_many(request, user, db, rows, bulk):
    throttle(request, user)
    key = request.headers.get("idempotency-key")
    if bulk and not key:
        raise HTTPException(400, "Supply an Idempotency-Key for bulk imports")
    if key:
        identity = digest(f"{user.id}:{request.url.path}:{key}")
        fingerprint = digest(json.dumps(rows, sort_keys=True))
        receipt = db.get(Receipt, identity)
        if receipt and utc(receipt.at) > now() - timedelta(days=1):
            if receipt.fingerprint != fingerprint:
                raise HTTPException(409, "Idempotency key already used")
            results = receipt.result
            return respond(db, user, results, bulk)
        if receipt:
            db.delete(receipt)
            db.flush()
        receipt = Receipt(id=identity, fingerprint=fingerprint)
        db.add(receipt)
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, "Request in progress. Retry with the same key.")
    repo = URLRepository(db, user.id)
    results = []
    for row in rows:
        try:
            link = repo.create(Create.model_validate(row))
            flag(db, link)
            results.append({"id": link.id, "code": link.short_code, "status": 201})
        except (ValidationError, HTTPException) as e:
            if not bulk:
                raise
            results.append(
                {
                    "status": getattr(e, "status_code", 422),
                    "error": e.detail
                    if isinstance(e, HTTPException)
                    else e.errors()[0]["msg"],
                }
            )
    if key:
        receipt.result = results
    db.commit()
    return respond(db, user, results, bulk)


def respond(db, user, results, bulk):
    if bulk:
        return {"data": results}
    link = URLRepository(db, user.id).owned(id=results[0]["id"])
    return {"status": "success", "data": serialize(link)}


@router.post("/urls", status_code=201)
def create(data: Create, request: Request, user: Account, db: DB):
    return create_many(
        request, user, db, [data.model_dump(mode="json", exclude_unset=True)], False
    )


@router.post("/links/bulk", status_code=201)
def bulk(rows: list[dict], request: Request, user: Account, db: DB):
    if not 1 <= len(rows) <= 100:
        raise HTTPException(422, "Send 1 to 100 rows")
    return create_many(request, user, db, rows, True)


@router.get("/urls")
def links(
    user: Account,
    db: DB,
    q: str = Query("", max_length=256),
    tag: str = Query("", max_length=40),
    status: Literal["", "active", "paused", "expired", "blocked"] = "",
    sort: Literal["clicks", "newest", "oldest"] = "newest",
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    cursor: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    query = URLRepository(db, user.id).search(q, tag, status, start, end, sort)
    rows = query.offset(cursor).limit(limit + 1).all()
    return dict(
        status="success",
        data=[serialize(link, n) for link, n in rows[:limit]],
        next_cursor=cursor + limit if len(rows) > limit else None,
        total=query.order_by(None).count(),
    )


@router.get("/urls/{code}/info")
@router.get("/urls/{code}")
def detail(code: str, user: Account, db: DB):
    link, n = URLRepository(db, user.id).search().filter(
        URL.short_code == code
    ).first() or (None, 0)
    if not link:
        raise HTTPException(404, "Link not found")
    return dict(status="success", data=serialize(link, n))


@router.patch("/urls/{code}")
def update(code: str, data: Edit, user: Account, db: DB):
    link = URLRepository(db, user.id).owned(short_code=code)
    previous = link.risk
    apply(link, data)
    if link.risk != previous:
        flag(db, link)
    db.commit()
    return dict(status="success", data=serialize(link))


@router.delete("/urls/{code}")
def remove(code: str, user: Account, db: DB):
    link = URLRepository(db, user.id).owned(short_code=code)
    link.state = "deleted"
    link.original_url = link.tags = link.title = link.description = ""
    link.password = link.owner = None
    link.rules = []
    link.variants = []
    link.risk = {}
    db.commit()
    return dict(status="success", message="Link deleted")


@router.get("/links/{link_id}/qr")
def qr(link_id: int, user: Account, db: DB, download: bool = True):
    link = URLRepository(db, user.id).owned(id=link_id)
    svg = qrcode.make(
        serialize(link)["short_url"], image_factory=SvgPathImage, border=4
    ).to_string()
    headers = (
        {"Content-Disposition": f'attachment; filename="{link.short_code}.svg"'}
        if download
        else {}
    )
    return Response(svg, media_type="image/svg+xml", headers=headers)


def csv_file(name, rows):
    stream = io.StringIO()
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow(
            [
                "'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v
                for v in row
            ]
        )
    return Response(
        stream.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


@router.get("/exports/links")
def export(user: Account, db: DB):
    limit("export", user.id, 10)
    rows = [["Code", "Title", "URL", "Tags", "Status", "Clicks"]]
    for link, n in URLRepository(db, user.id).search().limit(5000):
        rows.append(
            [link.short_code, link.title, link.original_url, link.tags, link.status, n]
        )
    return csv_file("links", rows)
