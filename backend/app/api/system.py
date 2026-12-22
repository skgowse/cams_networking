from typing import Annotated

from fastapi import APIRouter, Depends

from app.cctv.registry import list_supported_vendors
from app.core.config import get_settings
from app.core.rbac import CurrentPrincipal, RoleName, require_roles

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/architecture-status")
def architecture_status() -> dict:
    settings = get_settings()
    return {
        "platform": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "architectural_invariants": {
            "vendor_agnostic_cctv": True,
            "frontend_direct_camera_access": False,
            "networking_decoupled_from_ai": True,
            "ai_can_submit_to_ecap": False,
            "faculty_approval_required": True,
        },
        "adapters": {
            "network_monitor_mode": settings.NETWORK_MONITOR_MODE,
            "cctv_adapter_mode": settings.CCTV_ADAPTER_MODE,
            "ecap_adapter_mode": settings.ECAP_ADAPTER_MODE,
            "stream_proxy_enabled": settings.STREAM_PROXY_ENABLED,
        },
        "supported_cctv_vendors": list_supported_vendors(),
    }


@router.get("/admin-diagnostics")
def admin_diagnostics(
    principal: Annotated[
        CurrentPrincipal, Depends(require_roles(RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN))
    ],
) -> dict:
    return {
        "status": "authorized",
        "actor_user_id": principal.user_id,
        "college_id": principal.college_id,
        "roles": [r.value for r in principal.roles],
    }
