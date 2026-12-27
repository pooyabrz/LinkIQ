from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError
from starlette.exceptions import HTTPException

from app.core.config import settings
from app.core.security import DB
from app.routers import auth, public, url_router
from app.services import analytics

assets = Path(__file__).parent / "static"
app = FastAPI(
    title="LinkIQ",
    version="1.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
app.mount("/static", StaticFiles(directory=assets), name="static")
for module in (auth, url_router, analytics, public):
    app.include_router(module.router, prefix="/api/v1")


def error(request, status, message, headers=None):
    if (
        request.method == "GET"
        and "text/html" in request.headers.get("accept", "")
        and (
            request.url.path.startswith("/api/v1/u/")
            or not request.url.path.startswith("/api/")
        )
    ):
        return FileResponse(assets / "public.html", status_code=status, headers=headers)
    code = "ALIAS_CONFLICT" if message == "Alias is unavailable" else f"HTTP_{status}"
    return JSONResponse(
        {"error": dict(code=code, message=message, request_id=request.state.id)},
        status_code=status,
        headers=headers,
    )


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(request, exc.status_code, exc.detail, exc.headers)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    field = exc.errors()[0]
    return error(request, 422, f"{field['loc'][-1]} • {field['msg']}")


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    if isinstance(exc, StaleDataError):
        return error(request, 409, "Link changed. Refresh to try again.")
    return error(request, 503, "Service temporarily unavailable")


@app.middleware("http")
async def protect(request: Request, call_next):
    request.state.id = str(uuid4())
    origin = settings.BASE_URL
    valid_hosts = {urlsplit(origin).netloc}
    if settings.local:
        valid_hosts.update(
            f"{h}:{urlsplit(origin).port or 80}" for h in ("localhost", "127.0.0.1")
        )
    if request.headers.get("host", "").lower() not in valid_hosts:
        return error(request, 400, "Invalid host")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if (
            request.headers.get("origin", origin) != origin
            and request.headers.get("origin")
            != f"{request.url.scheme}://{request.headers['host']}"
        ):
            return error(request, 403, "Invalid origin")
        if request.headers.get("sec-fetch-site") == "cross-site":
            return error(request, 403, "Invalid origin")
        if (
            "session" in request.cookies
            and request.headers.get("x-linkiq") != "1"
            and not request.headers.get("authorization")
        ):
            return error(request, 403, "Missing X-LinkIQ header")
        if (
            request.method != "DELETE"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return error(request, 415, "Use JSON")
        if (
            request.headers.get("transfer-encoding")
            or int(request.headers.get("content-length", "0")) > 524288
        ):
            return error(request, 413, "Request too large")
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.id
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    if origin.startswith("https://"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
    return response


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(assets / "index.html")


@app.get("/health")
@app.get("/health/live")
def live():
    return {"status": "healthy"}


@app.get("/health/ready")
def ready(db: DB):
    db.execute(text("SELECT id FROM urls LIMIT 1"))
    return {"status": "ready"}


app.include_router(public.redirects)
