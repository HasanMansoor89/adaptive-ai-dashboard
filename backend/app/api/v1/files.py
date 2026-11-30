from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_job_queue, get_storage
from app.core.config import Settings, get_settings
from app.infra.db import get_db
from app.infra.queue import JobQueue
from app.infra.storage import StorageAdapter, sanitize_filename
from app.models.entities import SourceFile, User
from app.schemas.files import BatchUploadResponse, FileOut
from app.services.files import (
    delete_owned_file,
    get_owned_file_or_404,
    list_project_files,
    reprocess_owned_file,
    to_file_out,
    upload_project_files,
)

router = APIRouter(tags=["files"])


@router.post(
    "/projects/{project_id}/files",
    response_model=BatchUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_files_endpoint(
    project_id: str,
    files: list[UploadFile] = File(default_factory=list),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    queue: JobQueue = Depends(get_job_queue),
    settings: Settings = Depends(get_settings),
) -> BatchUploadResponse:
    results = await upload_project_files(
        db,
        project_id=project_id,
        user_id=current_user.id,
        uploads=files,
        storage=storage,
        queue=queue,
        settings=settings,
    )
    return BatchUploadResponse(project_id=project_id, results=results)


@router.get("/projects/{project_id}/files", response_model=list[FileOut])
def list_files_endpoint(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> list[FileOut]:
    return list_project_files(
        db,
        project_id=project_id,
        owner_id=current_user.id,
        storage=storage,
        settings=settings,
    )


@router.get("/files/{file_id}", response_model=FileOut)
def get_file_endpoint(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> FileOut:
    file_row = get_owned_file_or_404(db, file_id=file_id, owner_id=current_user.id)
    return to_file_out(file_row, storage, settings)


@router.post("/files/{file_id}/reprocess", response_model=FileOut)
def reprocess_file_endpoint(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    queue: JobQueue = Depends(get_job_queue),
    settings: Settings = Depends(get_settings),
) -> FileOut:
    return reprocess_owned_file(
        db,
        file_id=file_id,
        owner_id=current_user.id,
        storage=storage,
        queue=queue,
        settings=settings,
    )


@router.delete("/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file_endpoint(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
) -> None:
    delete_owned_file(db, file_id=file_id, owner_id=current_user.id, storage=storage)


@router.get("/files/{file_id}/download")
def download_file_with_signed_token(
    file_id: str,
    token: str = Query(..., min_length=10),
    db: Session = Depends(get_db),
    storage: StorageAdapter = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> Response:
    storage_key = storage.verify_signed_download_token(
        token=token, file_id=file_id, secret_key=settings.secret_key
    )
    if storage_key is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or expired download link.",
        )

    file_row = db.get(SourceFile, file_id)
    if file_row is None or file_row.storage_key != storage_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")

    try:
        raw_bytes = storage.get_bytes(storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found."
        ) from exc

    safe_name = sanitize_filename(file_row.original_filename)
    return Response(
        content=raw_bytes,
        media_type=file_row.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
