from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["Health"])


@router.get("/health/live")
def liveness() -> dict:
    return {
        "status": "ok",
        "service": "smartattend-backend",
        "timestamp": datetime.now(UTC).isoformat(),
    }


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as exc:  # pragma: no cover
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "degraded", "database": "unreachable", "detail": str(exc)},
        )

    return {
        "status": "ready",
        "environment": settings.APP_ENV,
        "database": db_status,
        "modules": {
            "network_monitor_mode": settings.NETWORK_MONITOR_MODE,
            "cctv_adapter_mode": settings.CCTV_ADAPTER_MODE,
            "ecap_adapter_mode": settings.ECAP_ADAPTER_MODE,
            "ai_enabled": settings.AI_ENABLED,
            "ai_auto_submit_to_ecap": False,
        },
        "timestamp": datetime.now(UTC).isoformat(),
    }
