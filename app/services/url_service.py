import hmac
import ipaddress
import re
import secrets
import string
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    AliasChoices,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    model_validator,
)

from app.core.config import settings
from app.core.security import hasher
from app.models.url import URL, now, utc
from app.services.risk import assess
from app.utils.ttl import TTLManager

RESERVED = set(
    [
        "api",
        "static",
        "health",
        "docs",
        "redoc",
        "openapi",
        "metrics",
        "login",
        "register",
        "logout",
        "auth",
        "admin",
        "dashboard",
        "settings",
        "report",
        "reports",
        "help",
        "analytics",
        "links",
        "urls",
        "assets",
        "support",
    ]
)


class ShortCodeGenerator:
    ALPHABET = string.ascii_letters + string.digits

    @staticmethod
    def generate_random_code(length=7):
        return "".join(
            secrets.choice(ShortCodeGenerator.ALPHABET) for _ in range(length)
        )


def destination(value):
    try:
        parts = urlsplit(value)
        if (
            not re.match(r"^https?://", value, re.IGNORECASE)
            or not parts.hostname
            or parts.username is not None
            or parts.port == 0
            or parts.netloc.endswith(":")
            or re.search(r"[\s\\\x00-\x1f\x7f]", value)
            or "%" in parts.netloc
            or not parts.netloc.isascii()
        ):
            raise ValueError
        host = HttpUrl(f"{parts.scheme}://{parts.netloc}").host.rstrip(".").strip("[]")
        if (
            host != parts.hostname.rstrip(".").strip("[]")
            or host == urlsplit(settings.BASE_URL).hostname
        ):
            raise ValueError
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            if (
                not re.fullmatch(
                    r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])",
                    host,
                )
                or host.endswith((".localhost", ".internal", ".local", ".lan"))
                or len(host) > 253
            ):
                raise ValueError
        else:
            if not ip.is_global or ip.is_multicast:
                raise ValueError
    except (ValueError, AttributeError):
        raise ValueError(
            "Use a public HTTP or HTTPS destination without credentials"
        ) from None
    return value


Target = Annotated[str, Field(max_length=4096), AfterValidator(destination)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Rule(Input):
    destination_url: Target
    device: Literal["Desktop", "Mobile", "Tablet"] | None = None
    browser: Literal["Firefox", "Edge", "Chrome", "Safari"] | None = None
    country: str | None = Field(None, pattern="^[A-Z]{2}$")
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    enabled: bool = True

    @model_validator(mode="after")
    def period(self):
        if self.start and self.end and self.start >= self.end:
            raise ValueError("End must follow start")
        return self


class Variant(Input):
    track_conversions: bool = False
    destination_url: Target
    name: str = Field(pattern="^[a-zA-Z0-9_-]{1,32}$")
    weight: int = Field(ge=1, le=99, strict=True)

    @model_validator(mode="after")
    def attribution(self):
        from urllib.parse import parse_qs

        if self.track_conversions and "liq_event" in parse_qs(
            urlsplit(self.destination_url).query, keep_blank_values=True
        ):
            raise ValueError("liq_event is reserved for conversion tracking")
        return self


class Edit(Input):
    destination_url: Target | None = Field(
        None, validation_alias=AliasChoices("destination_url", "original_url")
    )
    title: str = Field("", max_length=160)
    description: str = Field("", max_length=1000)
    tags: list[Annotated[str, Field(pattern=r"^[\w-]{1,40}$")]] = Field(
        default_factory=list, max_length=20
    )
    expires_at: AwareDatetime | None = None
    password: str | None = Field(None, min_length=8, max_length=128)
    status: Literal["active", "paused"] = "active"
    rules: list[Rule] = Field(default_factory=list, max_length=20)
    variants: list[Variant] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def validate_fields(self):
        if "destination_url" in self.model_fields_set and not self.destination_url:
            raise ValueError("Destination required")
        if self.expires_at and self.expires_at <= now():
            raise ValueError("Expiry must be in the future")
        if self.variants and (
            sum(v.weight for v in self.variants) != 100
            or len({v.name for v in self.variants}) != len(self.variants)
        ):
            raise ValueError("Use distinct variant names and weights totaling 100")
        return self


class Create(Edit):
    destination_url: Target = Field(
        validation_alias=AliasChoices("destination_url", "original_url")
    )
    custom_alias: str | None = Field(None, pattern=r"^[A-Za-z0-9_-]{3,64}$")


def apply(link, data):
    fields = data.model_dump(mode="json", include=data.model_fields_set)
    for name in ("title", "description", "rules", "variants"):
        if name in fields:
            setattr(link, name, fields[name])
    if "tags" in fields:
        link.tags = ",".join(dict.fromkeys(t.lower() for t in data.tags))
    if "password" in fields:
        link.password = hasher.hash(data.password) if data.password else None
    if "expires_at" in fields:
        link.expires_at = data.expires_at.astimezone(UTC) if data.expires_at else None
    if "status" in fields:
        link.state = data.status
    if data.destination_url:
        link.original_url = data.destination_url
    if fields.keys() & {"destination_url", "rules", "variants"}:
        link.risk = assess(
            [link.original_url]
            + [r["destination_url"] for r in link.rules + link.variants]
        )


def new_link(owner, data):
    created = now()
    link = URL(
        owner=owner,
        created_at=created,
        expires_at=TTLManager.get_expiration_time(created),
        rules=[],
        variants=[],
    )
    apply(link, data)
    return link


def serialize(link, clicks=0):
    return dict(
        id=link.id,
        short_code=link.short_code,
        code=link.short_code,
        short_url=f"{settings.BASE_URL}/{link.short_code}",
        original_url=link.original_url,
        destination_url=link.original_url,
        created_at=utc(link.created_at),
        expires_at=utc(link.expires_at),
        is_expired=link.status == "expired",
        status=link.status,
        title=link.title,
        description=link.description,
        tags=link.tags.split(",") if link.tags else [],
        protected=bool(link.password),
        rules=link.rules,
        variants=link.variants,
        security=link.risk,
        clicks=clicks,
        revision=link.revision,
    )


def choose(link, signals, token, at):
    for i, r in enumerate(link.rules, 1):
        if not r["enabled"] or any(
            r[k] and r[k] != signals[k] for k in ("country", "browser", "device")
        ):
            continue
        if r["start"] and at < datetime.fromisoformat(r["start"]):
            continue
        if r["end"] and at >= datetime.fromisoformat(r["end"]):
            continue
        return r["destination_url"], f"v{link.revision} rule {i}", False
    if link.variants:
        identity = f"{link.id}:{link.revision}:{token}".encode()
        slot = (
            int.from_bytes(
                hmac.digest(settings.ASSIGNMENT_SECRET.encode(), identity, "sha256")
            )
            % 100
            if token and settings.ASSIGNMENT_SECRET
            else secrets.randbelow(100)
        )
        for v in link.variants:
            slot -= v["weight"]
            if slot < 0:
                return (
                    v["destination_url"],
                    f"v{link.revision} variant {v['name']}",
                    v.get("track_conversions", False),
                )
    return link.original_url, "Default", False
