from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import (
    CurrentPrincipal,
    RoleName,
    enforce_college_scope,
    get_current_principal,
    require_roles,
)
from app.db.session import get_db
from app.imports.catalog import build_template_bytes, list_category_metadata
from app.imports.service import (
    _get_job_for_college,
    apply_mapping_and_validate,
    confirm_and_execute_import,
    export_college_data,
    rollback_import_job,
    save_mapping_profile,
    serialize_import_job,
    upload_and_parse_file,
)
from app.imports.validator import build_error_report_bytes
from app.models import College, ImportError, ImportHistory, ImportJob, ImportMapping
from app.models.enums import DuplicateStrategy, ImportCategory
from app.schemas.imports import (
    ImportCategoryMetadata,
    ImportConfirmRequest,
    ImportErrorRead,
    ImportHistoryItemRead,
    ImportJobRead,
    ImportMappingApplyRequest,
    ImportMappingRead,
    ImportMappingSaveRequest,
    ImportRollbackResponse,
    ImportValidationResponse,
)

router = APIRouter(prefix="/imports", tags=["Bulk Import & Export"])

IMPORT_MANAGE_ROLES = (
    RoleName.SUPER_ADMIN,
    RoleName.COLLEGE_ADMIN,
    RoleName.HOD,
    RoleName.NETWORK_ENGINEER,
)
IMPORT_READ_ROLES = (
    RoleName.SUPER_ADMIN,
    RoleName.COLLEGE_ADMIN,
    RoleName.PRINCIPAL,
    RoleName.HOD,
    RoleName.NETWORK_ENGINEER,
)


def _require_college(db: Session, college_id: str) -> College:
    college = db.get(College, college_id)
    if college is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="College not found")
    return college


def _enforce_category_role(principal: CurrentPrincipal, category: ImportCategory) -> None:
    if any(r in principal.roles for r in (RoleName.SUPER_ADMIN, RoleName.COLLEGE_ADMIN)):
        return
    if RoleName.NETWORK_ENGINEER in principal.roles and category in (
        ImportCategory.CAMERAS,
        ImportCategory.NVR_DVRS,
        ImportCategory.CLASSROOMS,
    ):
        return
    if RoleName.HOD in principal.roles and category in (
        ImportCategory.FACULTY,
        ImportCategory.STUDENTS,
        ImportCategory.SUBJECTS,
        ImportCategory.TIMETABLE,
        ImportCategory.CLASSROOMS,
        ImportCategory.DEPARTMENTS,
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Role not permitted to manage '{category.value}' imports.",
    )


@router.get("/categories", response_model=list[ImportCategoryMetadata])
def get_import_categories(
    _: Annotated[CurrentPrincipal, Depends(get_current_principal)],
) -> list[ImportCategoryMetadata]:
    return list_category_metadata()


@router.get("/templates/{category}")
def download_import_template(
    category: ImportCategory,
    _: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    file_format: str = Query(default="xlsx", pattern="^(csv|xlsx)$"),
) -> Response:
    content, media_type, filename = build_template_bytes(category, file_format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/colleges/{college_id}/mappings", response_model=list[ImportMappingRead])
def list_college_mappings(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
    category: ImportCategory | None = None,
) -> list[ImportMappingRead]:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    stmt = select(ImportMapping).where(ImportMapping.college_id == college_id)
    if category:
        stmt = stmt.where(ImportMapping.category == category)
    rows = db.execute(stmt.order_by(ImportMapping.created_at.desc())).scalars().all()
    return [ImportMappingRead.model_validate(r) for r in rows]


@router.post("/colleges/{college_id}/mappings", response_model=ImportMappingRead)
def create_or_update_mapping_profile(
    college_id: str,
    payload: ImportMappingSaveRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> ImportMappingRead:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    _enforce_category_role(principal, payload.category)
    obj = save_mapping_profile(db, college_id=college_id, payload=payload, principal=principal)
    return ImportMappingRead.model_validate(obj)


@router.post("/colleges/{college_id}/upload", response_model=ImportJobRead, status_code=201)
async def upload_import_file(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_MANAGE_ROLES))],
    category: Annotated[ImportCategory, Form()],
    file: Annotated[UploadFile, File(...)],
    db: Session = Depends(get_db),
    duplicate_strategy: Annotated[DuplicateStrategy, Form()] = DuplicateStrategy.SKIP,
    mapping_profile_id: Annotated[str | None, Form()] = None,
) -> ImportJobRead:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    _enforce_category_role(principal, category)
    raw_bytes = await file.read()
    return upload_and_parse_file(
        db,
        college_id=college_id,
        category=category,
        filename=file.filename or "upload.csv",
        raw_bytes=raw_bytes,
        content_type=file.content_type,
        duplicate_strategy=duplicate_strategy,
        mapping_profile_id=mapping_profile_id,
        principal=principal,
    )


@router.get("/colleges/{college_id}/jobs/{job_id}", response_model=ImportJobRead)
def get_import_job_status(
    college_id: str,
    job_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
) -> ImportJobRead:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    job = _get_job_for_college(db, college_id, job_id)
    return serialize_import_job(db, job)


@router.post(
    "/colleges/{college_id}/jobs/{job_id}/validate",
    response_model=ImportValidationResponse,
)
def map_and_validate_job(
    college_id: str,
    job_id: str,
    payload: ImportMappingApplyRequest,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> ImportValidationResponse:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    job = _get_job_for_college(db, college_id, job_id)
    _enforce_category_role(principal, job.category)
    return apply_mapping_and_validate(
        db, college_id=college_id, job_id=job_id, payload=payload, principal=principal
    )


@router.get(
    "/colleges/{college_id}/jobs/{job_id}/errors",
    response_model=list[ImportErrorRead],
)
def list_job_errors(
    college_id: str,
    job_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[ImportErrorRead]:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    _get_job_for_college(db, college_id, job_id)
    errors = (
        db.execute(
            select(ImportError)
            .where(ImportError.job_id == job_id)
            .order_by(ImportError.row_number.asc())
        )
        .scalars()
        .all()
    )
    return [ImportErrorRead.model_validate(e) for e in errors]


@router.get("/colleges/{college_id}/jobs/{job_id}/errors/download")
def download_job_error_report(
    college_id: str,
    job_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
    file_format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
) -> Response:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    _get_job_for_college(db, college_id, job_id)
    errors = (
        db.execute(
            select(ImportError)
            .where(ImportError.job_id == job_id)
            .order_by(ImportError.row_number.asc())
        )
        .scalars()
        .all()
    )
    content, media_type, filename = build_error_report_bytes(errors, file_format)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/colleges/{college_id}/jobs/{job_id}/confirm", response_model=ImportJobRead)
def confirm_import_job(
    college_id: str,
    job_id: str,
    payload: ImportConfirmRequest,
    background_tasks: BackgroundTasks,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> ImportJobRead:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    job = _get_job_for_college(db, college_id, job_id)
    _enforce_category_role(principal, job.category)
    return confirm_and_execute_import(
        db,
        college_id=college_id,
        job_id=job_id,
        payload=payload,
        principal=principal,
        background_tasks=background_tasks,
    )


@router.post(
    "/colleges/{college_id}/jobs/{job_id}/rollback",
    response_model=ImportRollbackResponse,
)
def rollback_import(
    college_id: str,
    job_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_MANAGE_ROLES))],
    db: Session = Depends(get_db),
) -> ImportRollbackResponse:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    job = _get_job_for_college(db, college_id, job_id)
    _enforce_category_role(principal, job.category)
    return rollback_import_job(db, college_id=college_id, job_id=job_id, principal=principal)


@router.get("/colleges/{college_id}/history", response_model=list[ImportJobRead])
def list_import_history_jobs(
    college_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
    category: ImportCategory | None = None,
) -> list[ImportJobRead]:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    stmt = select(ImportJob).where(ImportJob.college_id == college_id)
    if category:
        stmt = stmt.where(ImportJob.category == category)
    jobs = db.execute(stmt.order_by(ImportJob.created_at.desc()).limit(100)).scalars().all()
    return [serialize_import_job(db, j) for j in jobs]


@router.get(
    "/colleges/{college_id}/jobs/{job_id}/history",
    response_model=list[ImportHistoryItemRead],
)
def list_job_mutation_history(
    college_id: str,
    job_id: str,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
) -> list[ImportHistoryItemRead]:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    _get_job_for_college(db, college_id, job_id)
    entries = (
        db.execute(
            select(ImportHistory)
            .where(ImportHistory.job_id == job_id)
            .order_by(ImportHistory.created_at.asc())
        )
        .scalars()
        .all()
    )
    return [ImportHistoryItemRead.model_validate(e) for e in entries]


@router.get("/colleges/{college_id}/export/{category}")
def export_category_data(
    college_id: str,
    category: ImportCategory,
    principal: Annotated[CurrentPrincipal, Depends(require_roles(*IMPORT_READ_ROLES))],
    db: Session = Depends(get_db),
    file_format: str = Query(default="xlsx", pattern="^(csv|xlsx)$"),
) -> Response:
    _require_college(db, college_id)
    enforce_college_scope(principal, college_id)
    content, media_type, filename = export_college_data(
        db,
        college_id=college_id,
        category=category,
        file_format=file_format,
        principal=principal,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
