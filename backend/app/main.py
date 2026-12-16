"""HTTP entry point. Database migrations run under a PostgreSQL advisory lock."""

from contextlib import asynccontextmanager
import hmac
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError, TimeoutError as PoolTimeoutError
from app.config import get_settings
from app.database.session import Database, make_engine
from app.database.bootstrap import migrate
from app.domain.errors import DomainError
from app.auth.security import valid_csrf


def create_app(settings=None, database=None):
    settings = settings or get_settings()
    database = database or Database(make_engine(settings.database_url.get_secret_value()))

    @asynccontextmanager
    async def lifespan(app):
        if settings.auto_migrate:
            migrate(settings)
        yield
        database.engine.dispose()

    app = FastAPI(title="QUANTUM Smart Delivery Planner API", version="1.0.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.database = database
    from app.services.geocoding import Geocoder

    app.state.geocoder = Geocoder()
    from app.services.map_tiles import MapTiles

    app.state.map_tiles = MapTiles()
    from app.services.road_routes import RoadRoutes

    app.state.road_routes = RoadRoutes()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key", "If-Match", "Last-Event-ID"],
    )

    def error(status, code, message, details=None):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message, "details": details or {}},
                "detail": message,
            },
        )

    @app.middleware("http")
    async def security(request: Request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            if origin and origin not in settings.cors_origins:
                return error(403, "ORIGIN_FORBIDDEN", "İstek kaynağına izin verilmiyor.")
            if request.url.path not in {"/api/auth/login", "/api/v1/auth/login"}:
                token = request.cookies.get("qsdp_csrf", "")
                header = request.headers.get("x-csrf-token", "")
                if (
                    not token
                    or not hmac.compare_digest(token.encode(), header.encode())
                    or not valid_csrf(token, settings)
                ):
                    return error(403, "CSRF_INVALID", "Güvenlik anahtarını yenileyin.")
            length = request.headers.get("content-length", "0")
            if not length.isdigit() or int(length) > 2_500_000:
                return error(413, "REQUEST_TOO_LARGE", "Dosya veya istek boyutu sınırı aşıldı.")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if not request.url.path.startswith("/api/v1/locations/tiles/") or response.status_code != 200:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(DomainError)
    async def domain_error(request, exc):
        return error(exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return error(
            422,
            "VALIDATION_ERROR",
            "Gönderilen alanları kontrol edin.",
            {"fields": [{"path": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in exc.errors()]},
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error(request, exc):
        return error(409, "DATA_CONFLICT", "Kayıt ilişkisi veya benzersizlik kuralı sağlanmıyor.")

    @app.exception_handler(OperationalError)
    async def unavailable(request, exc):
        return error(503, "DATABASE_UNAVAILABLE", "Veritabanına şu anda erişilemiyor.")

    @app.exception_handler(PoolTimeoutError)
    async def pool_busy(request, exc):
        return error(503, "DATABASE_BUSY", "Sunucu şu anda yoğun. Biraz bekleyip yeniden deneyin.")

    from app.api import (
        auth,
        users,
        resources,
        operations,
        plans,
        runs,
        experiments,
        driver,
        locations,
        lifecycle,
        road_geometry,
        route_report,
        quantum_capabilities,
    )
    from app.schemas.responses import ErrorOut

    for module in (
        auth,
        users,
        resources,
        operations,
        plans,
        runs,
        experiments,
        driver,
        locations,
        lifecycle,
        road_geometry,
        route_report,
        quantum_capabilities,
    ):
        app.include_router(
            module.router,
            prefix="/api/v1",
            responses={
                code: {"model": ErrorOut, "description": description}
                for code, description in [
                    (400, "Malformed request"),
                    (401, "Authentication required"),
                    (403, "Permission or CSRF denied"),
                    (404, "Scoped resource not found"),
                    (409, "Version or state conflict"),
                    (422, "Validation failed"),
                    (429, "Rate or queue limit"),
                    (503, "External service unavailable"),
                ]
            },
        )
        app.include_router(module.router, prefix="/api", include_in_schema=False)

    @app.get("/api/v1/health", tags=["System"])
    @app.get("/api/health", include_in_schema=False)
    def health():
        try:
            with database.engine.connect() as conn:
                version = conn.scalar(text("SELECT postgis_lib_version()"))
                schema = conn.scalar(text("SELECT version_num FROM alembic_version"))
            return {"status": "ok", "database": "connected", "postgis": version, "schema": schema}
        except Exception:
            return error(503, "DATABASE_UNAVAILABLE", "Veritabanı hazır değil.")

    original_openapi = app.openapi

    def documented_openapi():
        document = original_openapi()
        document.setdefault("components", {}).setdefault("securitySchemes", {})["SessionCookie"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": "qsdp_session",
        }
        public = {
            "/api/v1/auth/login",
            "/api/v1/auth/csrf",
            "/api/v1/auth/register",
            "/api/v1/auth/registration-organizations",
            "/api/v1/auth/verify-email",
            "/api/v1/auth/forgot-password",
            "/api/v1/auth/reset-password",
            "/api/v1/health",
        }
        for path, path_operations in document["paths"].items():
            for method, operation in path_operations.items():
                if method not in {"get", "post", "put", "patch", "delete"}:
                    continue
                if path not in public:
                    operation["security"] = [{"SessionCookie": []}]
                parameters = operation.setdefault("parameters", [])
                parameters[:] = [
                    parameter
                    for parameter in parameters
                    if parameter.get("name") not in {"X-CSRF-Token", "Idempotency-Key"}
                ]
                if method in {"post", "put", "patch", "delete"} and path != "/api/v1/auth/login":
                    parameters.append(
                        {
                            "in": "header",
                            "name": "X-CSRF-Token",
                            "required": True,
                            "schema": {"type": "string"},
                            "description": "GET /auth/csrf response token, equal to qsdp_csrf cookie.",
                        }
                    )
                if method == "post" and path in {
                    "/api/v1/orders",
                    "/api/v1/events",
                    "/api/v1/runs",
                    "/api/v1/planning-runs",
                    "/api/v1/experiments/runs",
                    "/api/v1/order-imports",
                    "/api/v1/orders/import",
                }:
                    parameters.append(
                        {
                            "in": "header",
                            "name": "Idempotency-Key",
                            "required": True,
                            "schema": {"type": "string", "format": "uuid"},
                        }
                    )
        return document

    app.openapi = documented_openapi
    return app


app = create_app()
