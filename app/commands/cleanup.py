"""Run periodically with python -m app.commands.cleanup."""

import argparse
from datetime import timedelta

from app.core.config import settings
from app.core.db import SessionLocal
from app.models.url import (
    URL,
    Bucket,
    Conversion,
    Credential,
    Event,
    PendingEvent,
    Receipt,
    Report,
    now,
)


def cleanup(dry_run=False, batch_size=500):
    with SessionLocal() as db:
        at = now()
        expired = (
            db.query(URL)
            .filter(
                URL.expires_at <= at, URL.is_expired.is_(False), URL.state != "deleted"
            )
            .limit(batch_size)
            .all()
        )
        for link in expired:
            link.is_expired = True
            link.original_url = link.title = link.tags = link.description = ""
            link.password = None
            link.rules = []
            link.variants = []
            link.risk = {}
        result = {"expired": len(expired)}
        for model, col, days in [
            (Credential, Credential.expires_at, 0),
            (Receipt, Receipt.at, 1),
            (PendingEvent, PendingEvent.at, settings.RAW_DAYS),
            (Conversion, Conversion.at, settings.AGGREGATE_DAYS),
            (Event, Event.at, settings.RAW_DAYS),
            (Bucket, Bucket.hour, settings.AGGREGATE_DAYS),
            (Report, Report.at, settings.SECURITY_DAYS),
        ]:
            records = (
                db.query(model)
                .filter(col < at - timedelta(days=days))
                .limit(batch_size)
                .all()
            )
            result[model.__tablename__] = len(records)
            for row in records:
                db.delete(row)
        if not dry_run:
            db.commit()
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        choices=range(1, 10001),
        metavar="1..10000",
    )
    args = parser.parse_args()
    print(cleanup(args.dry_run, args.batch_size))
