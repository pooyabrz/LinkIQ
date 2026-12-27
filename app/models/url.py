from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def now():
    return datetime.now(UTC)


def utc(value):
    return value.replace(tzinfo=UTC) if value else None


def timestamp(**kw):
    return Column(DateTime(timezone=True), **kw)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password = Column(String, nullable=False)
    verified = Column(Boolean, default=False)
    created_at = timestamp(default=now)


class Credential(Base):
    __tablename__ = "credentials"
    id = Column(Integer, primary_key=True)
    owner = Column(ForeignKey("users.id"), index=True)
    digest = Column(String, unique=True, nullable=False)
    kind = Column(String, nullable=False)
    name = Column(String)
    scopes = Column(JSON)
    expires_at = timestamp(index=True)
    last_used = timestamp()


class URL(Base):
    __tablename__ = "urls"
    id = Column(Integer, primary_key=True)
    owner = Column(ForeignKey("users.id"))
    original_url = Column(String, nullable=False)
    short_code = Column(String(64), nullable=False, unique=True)
    created_at = timestamp(default=now)
    is_expired = Column(Boolean, default=False)
    expires_at = timestamp(index=True)
    state = Column(String, default="active")
    title = Column(String, default="")
    description = Column(String, default="")
    tags = Column(String, default="")
    password = Column(String)
    revision = Column(Integer, default=1)
    rules = Column(JSON, default=list)
    variants = Column(JSON, default=list)
    risk = Column(JSON, default=dict)
    blocked = Column(Boolean, default=False)
    __table_args__ = (Index("ix_owner_created", "owner", "created_at", "id"),)
    __mapper_args__ = {"version_id_col": revision}

    @property
    def status(self):
        if self.state == "deleted":
            return "deleted"
        if self.blocked:
            return "blocked"
        if self.is_expired or (self.expires_at and utc(self.expires_at) <= now()):
            return "expired"
        return self.state


class Event(Base):
    __tablename__ = "events"
    id = Column(String, primary_key=True)
    link = Column(ForeignKey("urls.id"))
    at = timestamp(index=True)
    dimensions = Column(JSON)
    __table_args__ = (Index("ix_event_time", "link", "at"),)


class Bucket(Base):
    __tablename__ = "buckets"
    id = Column(Integer, primary_key=True)
    link = Column(ForeignKey("urls.id"))
    hour = timestamp(index=True)
    device = Column(String)
    browser = Column(String)
    country = Column(String)
    referrer = Column(String)
    route = Column(String)
    bot = Column(Boolean)
    clicks = Column(Integer)
    __table_args__ = (
        UniqueConstraint(
            "link", "hour", "device", "browser", "country", "referrer", "route", "bot"
        ),
    )


class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True)
    link = Column(ForeignKey("urls.id"))
    reason = Column(String)
    at = timestamp(default=now)
    moderator = Column(ForeignKey("users.id"))
    resolution = Column(String)


class Receipt(Base):
    __tablename__ = "receipts"
    id = Column(String, primary_key=True)
    fingerprint = Column(String)
    result = Column(JSON)
    at = timestamp(default=now)


class PendingEvent(Base):
    __tablename__ = "pending_events"
    id = Column(String, primary_key=True)
    link = Column(ForeignKey("urls.id"))
    at = timestamp(index=True)
    dimensions = Column(JSON)
    attempts = Column(Integer, default=0)
    retry_at = timestamp(default=now, index=True)


class Conversion(Base):
    __tablename__ = "conversions"
    id = Column(String, primary_key=True)
    event = Column(String, unique=True, nullable=False)
    link = Column(ForeignKey("urls.id"), index=True)
    at = timestamp(index=True)
    attributed_at = timestamp(default=now)
    route = Column(String)
