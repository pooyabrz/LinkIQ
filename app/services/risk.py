"""Local, review-only URL signals and optional logistic model. No network I/O."""

import json
import logging
import math
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from app.core.config import settings
from app.models.url import now

FEATURES = (
    "Bias",
    "Deep subdomain",
    "Internationalized hostname",
    "Long URL",
    "Sensitive phrase",
    "Insecure HTTP",
    "Many digits",
    "Encoded characters",
)


def features(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    return [
        1,
        int(host.count(".") >= 4),
        int("xn--" in host),
        int(len(url) > 500),
        int(
            bool(
                re.search("verify-account|wallet-recovery|confirm-password", url, re.I)
            )
        ),
        int(parts.scheme == "http"),
        int(sum(c.isdigit() for c in host) > 4),
        int(url.count("%") >= 4),
    ]


def probability(weights, row):
    z = sum(a * b for a, b in zip(weights, row, strict=True))
    return 1 / (1 + math.exp(-max(-50, min(z, 50))))


@lru_cache(maxsize=1)
def load(path):
    try:
        model = json.loads(Path(path).read_text())
        if model["features"] != list(FEATURES) or not isinstance(model["version"], str):
            raise ValueError
        if len(model["weights"]) != len(FEATURES) or not all(
            math.isfinite(x) for x in model["weights"]
        ):
            raise ValueError
        return model
    except (OSError, KeyError, ValueError, TypeError, OverflowError):
        logging.warning("Risk model unavailable")
        return None


def assess(urls):
    rows = [features(url) for url in urls]
    reasons = [FEATURES[i] for i in range(1, 5) if any(row[i] for row in rows)]
    model = load(settings.RISK_MODEL) if settings.RISK_MODEL else None
    score = max(probability(model["weights"], row) for row in rows) if model else None
    status = (
        "suspicious"
        if reasons
        else "unknown"
        if settings.RISK_MODEL and not model
        else "unflagged"
    )
    return dict(
        version=model["version"] if model else "lexical-1",
        status=status,
        reasons=reasons,
        shadow_score=score,
        evaluated_at=now().isoformat(),
    )
