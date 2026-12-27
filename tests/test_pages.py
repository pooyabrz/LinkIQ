import json

import pytest

BASE = "https://pooyabrz.github.io/url-shortener/"
LINK = {
    "code": "example",
    "title": "Example <test>",
    "destination_url": "https://example.org/page?a=1&b=2#frag",
}


def test_static_build(tmp_path, monkeypatch):
    from pages.build import build
    from pages import build as module

    source = tmp_path / "input.json"
    source.write_text(json.dumps([LINK]))
    site = tmp_path / "public"
    seen = []
    make = module.qrcode.make

    def capture(value, **kwargs):
        seen.append(value)
        return make(value, **kwargs)

    monkeypatch.setattr(module.qrcode, "make", capture)
    build(BASE.rstrip("/"), site, source)
    assert seen == [BASE + "example/"]
    assert (site / "static/qr-example.svg").is_file()
    assert not (site / "static/app.js").exists()
    html = (site / "example/index.html").read_text()
    assert "Example &lt;test&gt;" in html
    assert 'href="https://example.org/page?a=1&amp;b=2#frag"' in html
    with pytest.raises(ValueError, match="empty output"):
        build(BASE, site, source)


@pytest.mark.parametrize(
    "change",
    [
        dict(code="../outside"),
        dict(code="STATIC"),
        dict(code="EXAMPLE"),
        dict(code="bad", destination_url="javascript:alert(1)"),
        dict(code="bad", destination_url="https://127.0.0.1/path"),
        dict(code="bad", destination_url=BASE + "example/"),
        dict(code="bad", password="secret"),
    ],
)
def test_pages_rejects_unsafe_entries(change):
    from pages.build import validate

    with pytest.raises(ValueError):
        validate([LINK, LINK | change], BASE)
