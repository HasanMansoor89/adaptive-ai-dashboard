from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_storage
from app.core.config import Settings, get_settings
from app.infra.db import get_db
from app.infra.storage import StorageAdapter, sanitize_filename
from app.models.entities import ExportRecord, User
from app.schemas.exports import (
    ExcelExportPreviewOut,
    ExcelExportRequest,
    ExportRecordOut,
    PdfReportRequest,
)
from app.services.exports import (
    generate_excel_export,
    list_project_exports,
    preview_excel_export,
)
from app.services.reports import generate_pdf_report

router = APIRouter(tags=["exports"])


@router.post(
    "/projects/{project_id}/exports/xlsx/preview",
    response_model=ExcelExportPreviewOut,
)
def preview_excel_export_endpoint(
    project_id: str,
    body: ExcelExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExcelExportPreviewOut:
    return preview_excel_export(db, project_id=project_id, owner_id=current_user.id, req=body)


@router.post(
    "/projects/{project_id}/exports/xlsx",
    response_model=ExportRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def create_excel_export_endpoint(
    project_id: str,
    body: ExcelExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> ExportRecordOut:
    return generate_excel_export(
        db,
        project_id=project_id,
        owner_id=current_user.id,
        req=body,
        storage=storage,
        settings=settings,
    )


@router.post(
    "/projects/{project_id}/reports/pdf",
    response_model=ExportRecordOut,
    status_code=status.HTTP_201_CREATED,
)
def create_pdf_report_endpoint(
    project_id: str,
    body: PdfReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> ExportRecordOut:
    return generate_pdf_report(
        db,
        project_id=project_id,
        owner_id=current_user.id,
        req=body,
        storage=storage,
        settings=settings,
    )


@router.get("/projects/{project_id}/exports", response_model=list[ExportRecordOut])
def list_exports_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> list[ExportRecordOut]:
    return list_project_exports(
        db,
        project_id=project_id,
        owner_id=current_user.id,
        storage=storage,
        settings=settings,
    )


@router.get("/exports/{export_id}/download")
def download_export_endpoint(
    export_id: str,
    token: str = Query(..., min_length=10),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> Response:
    storage_key = storage.verify_signed_download_token(
        token=token, file_id=export_id, secret_key=settings.secret_key
    )
    if storage_key is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or expired export download link.",
        )

    record = db.get(ExportRecord, export_id)
    if record is None or record.storage_key != storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found.")

    raw_bytes = storage.get_bytes(storage_key)
    media_type = (
        "application/pdf"
        if record.output_type == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    safe_name = sanitize_filename(record.filename)
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
