"""Point d'entrée FastAPI — Quincaillerie Laurentienne."""

import asyncio
import contextlib
import logging
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.logging import configure_logging, request_id_var
from app.core.ratelimit import limiter
from app.routers import admin, auth, catalog, me, orders, staff
from app.tasks import jobs

settings = get_settings()
configure_logging("DEBUG" if settings.debug else "INFO")
log = logging.getLogger("ql.http")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    task = None
    if settings.background_jobs_enabled:
        task = asyncio.create_task(jobs.loop())
    yield
    if task:
        task.cancel()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="API REST versionnée consommée par le web (React), le mobile (Expo) et le bureau (C#).",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
    openapi_url="/openapi.json",
)
app.state.limiter = limiter

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # ENF-03 : origines connues seulement
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Client-Type", "X-Request-ID"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex
    rid = rid[:64]
    token = request_id_var.set(rid)
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        request_id_var.reset(token)
    duration = round((time.perf_counter() - start) * 1000, 1)
    response.headers["X-Request-ID"] = rid
    # En-têtes de sécurité (ENF-03, OWASP A05)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    if request.url.path.startswith("/docs"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com"
        )
    else:
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    if request.url.path.startswith(settings.api_prefix) and request.method == "GET":
        response.headers.setdefault("Cache-Control", "no-store")
    token = request_id_var.set(rid)
    log.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration,
        },
    )
    request_id_var.reset(token)
    return response


# ---------------- Gestion uniforme des erreurs ----------------
@app.exception_handler(ApiError)
async def api_error(request: Request, exc: ApiError):
    return JSONResponse({"detail": exc.detail, "code": exc.code, **exc.extra}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(x) for x in e["loc"][1:]), "type": e["type"], "msg": e["msg"]} for e in exc.errors()
    ]
    return JSONResponse({"detail": "Données invalides", "code": "validation_error", "errors": errors}, status_code=422)


@app.exception_handler(RateLimitExceeded)
async def rate_limited(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        {"detail": "Trop de requêtes", "code": "rate_limited"}, status_code=429, headers={"Retry-After": "60"}
    )


@app.exception_handler(IntegrityError)
async def integrity_error(request: Request, exc: IntegrityError):
    # Filet de sécurité : une contrainte de la BD (ex. CHECK reserved <= on_hand) a bloqué l'écriture.
    log.warning("integrity error", extra={"event": "db.integrity"})
    return JSONResponse({"detail": "Conflit de données", "code": "conflict"}, status_code=409)


@app.exception_handler(OperationalError)
async def db_unavailable(request: Request, exc: OperationalError):
    log.error("database unavailable", extra={"event": "db.unavailable"})
    return JSONResponse(
        {"detail": "Service temporairement indisponible", "code": "service_unavailable"}, status_code=503
    )


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("unhandled error")
    return JSONResponse({"detail": "Erreur interne", "code": "internal_error"}, status_code=500)


for r in (auth.router, catalog.router, orders.router, staff.router, admin.router, me.router):
    app.include_router(r, prefix=settings.api_prefix)


@app.get("/health", tags=["health"])
def root_health() -> dict:
    return {"status": "ok"}


Path(settings.media_dir).mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
