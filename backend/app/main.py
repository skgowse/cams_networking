import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    ai,
    attendance,
    auth,
    cctv,
    colleges,
    health,
    imports,
    monitoring,
    networking,
    streaming,
    system,
    timetable,
)
from app.core.config import get_settings, validate_production_settings
from app.core.logging import configure_logging
from app.core.metrics import HTTP_REQUEST_COUNT, HTTP_REQUEST_LATENCY, metrics_response


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.APP_ENV == "production":
        violations = validate_production_settings(settings)
        if violations:
            raise RuntimeError(f"Unsafe production configuration: {'; '.join(violations)}")
    configure_logging(settings.LOG_LEVEL)

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description=(
            "Multi-college, vendor-agnostic CCTV attendance, network topology monitoring, "
            "faculty verification, and eCAP integration platform."
        ),
        docs_url="/docs" if settings.APP_ENV != "production" else None,
        redoc_url="/redoc" if settings.APP_ENV != "production" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )

    @app.middleware("http")
    async def security_headers_and_metrics(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start

        path = request.url.path
        HTTP_REQUEST_COUNT.labels(
            method=request.method, path=path, status_code=str(response.status_code)
        ).inc()
        HTTP_REQUEST_LATENCY.labels(method=request.method, path=path).observe(duration)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not path.startswith(("/docs", "/redoc", "/openapi.json")):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        if path.startswith(settings.API_V1_PREFIX):
            response.headers["Cache-Control"] = "no-store"
        if settings.APP_ENV in ("staging", "production"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(health.router)
    app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
    app.include_router(colleges.router, prefix=settings.API_V1_PREFIX)
    app.include_router(networking.router, prefix=settings.API_V1_PREFIX)
    app.include_router(cctv.router, prefix=settings.API_V1_PREFIX)
    app.include_router(streaming.router, prefix=settings.API_V1_PREFIX)
    app.include_router(monitoring.router, prefix=settings.API_V1_PREFIX)
    app.include_router(ai.router, prefix=settings.API_V1_PREFIX)
    app.include_router(timetable.router, prefix=settings.API_V1_PREFIX)
    app.include_router(attendance.router, prefix=settings.API_V1_PREFIX)
    app.include_router(imports.router, prefix=settings.API_V1_PREFIX)
    app.include_router(system.router, prefix=settings.API_V1_PREFIX)

    @app.get("/metrics", include_in_schema=False)
    def prometheus_metrics():
        return metrics_response()

    return app


app = create_app()
