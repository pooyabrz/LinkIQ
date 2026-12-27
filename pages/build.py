"""Build only public files into a fresh directory for GitHub Pages."""

import argparse
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import qrcode
from qrcode.image.svg import SvgPathFillImage

from app.services.url_service import RESERVED, destination

BLOCKED = RESERVED | {"index", "404", "qr", "_site"}
HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "app" / "static"


def validate(links, base):
    if not isinstance(links, list):
        raise ValueError("links.json must contain an array")
    codes = set()
    for row in links:
        if (
            not isinstance(row, dict)
            or set(row) != {"code", "title", "destination_url"}
            or not all(isinstance(v, str) for v in row.values())
        ):
            raise ValueError(
                "Each entry requires exactly code, title and destination_url strings"
            )
        code = row["code"]
        if (
            not re.fullmatch("[a-zA-Z0-9_-]{3,64}", code)
            or code.lower() in BLOCKED
            or code.lower() in codes
        ):
            raise ValueError(f"Invalid, duplicate or reserved code: {code}")
        codes.add(code.lower())
        target = row["destination_url"]
        if not row["title"].strip() or len(row["title"]) > 160 or len(target) > 4096:
            raise ValueError(f"Check title and destination length for {code}")
        destination(target)
        url = urlsplit(target)
        site = urlsplit(base)
        if url.hostname.rstrip(".") == site.hostname and url.path.startswith(site.path):
            raise ValueError(f"Links back into the Pages site are disallowed: {code}")


def build(base, output, source=HERE / "links.json"):
    base = base.rstrip("/") + "/"
    url = urlsplit(base)
    if (
        not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or not (
            url.scheme == "https"
            or (url.scheme == "http" and url.hostname in {"localhost", "127.0.0.1"})
        )
    ):
        raise ValueError(
            "Supply the public HTTPS Pages URL including the repository path"
        )
    links = json.loads(source.read_text(encoding="utf-8"))
    validate(links, base)
    if output.exists() and any(output.iterdir()):
        raise ValueError(
            "Choose an empty output directory to prevent publishing stale files"
        )
    assets = output / "static"
    assets.mkdir(parents=True)
    (assets / "reserved.json").write_text(json.dumps(sorted(BLOCKED)), encoding="utf-8")
    for name in ("style.css", "logo.svg"):
        shutil.copyfile(STATIC / name, assets / name)
    for name in ("pages.js", "pages.css", "redirect.js"):
        shutil.copyfile(HERE / name, assets / name)
    shutil.copyfile(HERE / "index.html", output / "index.html")
    (output / "links.json").write_text(json.dumps(links, indent=2), encoding="utf-8")
    for row in links:
        code = row["code"]
        folder = output / code
        folder.mkdir()
        target = html.escape(row["destination_url"], quote=True)
        (folder / "index.html").write_text(
            f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="referrer" content="no-referrer">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LinkIQ · {html.escape(row["title"])}</title>
<link rel="stylesheet" href="../static/style.css"></head>
<body class="center"><main class="panel"><h1>Opening link…</h1>
<a id="destination" href="{target}">Continue to {html.escape(urlsplit(row["destination_url"]).hostname)}</a>
</main><script src="../static/redirect.js"></script></body></html>""",
            encoding="utf-8",
        )
        qr = qrcode.make(f"{base}{code}/", image_factory=SvgPathFillImage, border=4)
        qr.save(str(assets / f"qr-{code}.svg"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--source", type=Path, default=HERE / "links.json")
    parser.add_argument("--output", type=Path, default=Path("_site"))
    args = parser.parse_args()
    build(args.base_url, args.output, args.source)
