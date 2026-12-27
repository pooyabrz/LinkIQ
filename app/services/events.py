"""Best-effort handoff after response, with optional durable SQL queue."""

from collections import Counter
from datetime import timedelta

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.db import SessionLocal
from app.models.url import Bucket, Event, PendingEvent, now, utc

metrics = Counter()
MAX_ATTEMPTS = 5


def aggregate(db, event):
    insert = sqlite_insert if db.bind.dialect.name == "sqlite" else pg_insert
    added = db.execute(
        insert(Event)
        .values(id=event.id, link=event.link, at=event.at, dimensions=event.dimensions)
        .on_conflict_do_nothing()
    )
    if not added.rowcount:
        return
    fields = dict(
        link=event.link,
        hour=event.at.replace(minute=0, second=0, microsecond=0),
        **event.dimensions,
    )
    stmt = insert(Bucket).values(**fields, clicks=1)
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=list(fields), set_={"clicks": Bucket.clicks + 1}
        )
    )


def record(link, at, dimensions, event_id):
    for _ in range(3):
        try:
            with SessionLocal.begin() as db:
                event = PendingEvent(
                    id=event_id, link=link, at=at, dimensions=dimensions
                )
                if settings.EVENT_WORKER:
                    if db.query(PendingEvent.id).count() >= settings.QUEUE_LIMIT:
                        metrics["dropped"] += 1
                        return
                    db.add(event)
                else:
                    aggregate(db, event)
            metrics["events"] += 1
            return
        except SQLAlchemyError:
            metrics["retries"] += 1
    metrics["dropped"] += 1


def consume():
    with SessionLocal.begin() as db:
        batch = (
            db.query(PendingEvent)
            .filter(
                PendingEvent.attempts < MAX_ATTEMPTS, PendingEvent.retry_at <= now()
            )
            .order_by(PendingEvent.at)
            .limit(100)
            .with_for_update(skip_locked=True)
            .all()
        )
        for event in batch:
            try:
                with db.begin_nested():
                    aggregate(db, event)
                db.delete(event)
            except (SQLAlchemyError, ValueError, TypeError, KeyError):
                event.attempts += 1
                event.retry_at = now() + timedelta(seconds=2**event.attempts)
        return len(batch)


def backlog(db):
    depth, oldest = (
        db.query(func.count(PendingEvent.id), func.min(PendingEvent.at))
        .filter(PendingEvent.attempts < MAX_ATTEMPTS)
        .one()
    )
    dead = db.query(PendingEvent).filter(PendingEvent.attempts >= MAX_ATTEMPTS).count()
    return dict(
        depth=depth,
        lag=int((now() - utc(oldest)).total_seconds()) if oldest else 0,
        dead=dead,
    )
