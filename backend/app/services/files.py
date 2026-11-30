import hashlib
import io
import zipfile
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pdfplumber
import xlrd
from fastapi import HTTPException, UploadFile, status
from pdfminer.pdfdocument import PDFPasswordIncorrect
from PIL import Image, UnidentifiedImageError
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.infra.queue import JobQueue
from app.infra.storage import StorageAdapter
from app.infra.vision import (
    GeminiVisionExtractionAdapter,
    UnconfiguredVisionAdapter,
    VisionExtractionAdapter,
)
from app.models.entities import Dashboard, Dataset, ExtractionRun, Project, SourceFile
from app.schemas.files import BatchFileResult, FileOut
from app.services.audit import record_audit_event
from app.services.projects import get_owned_project_or_404

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".webp"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}

_ALLOWED_CSV_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
    "application/octet-stream",
    "",
}
_ALLOWED_XLSX_MIMES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/octet-stream",
    "application/zip",
    "",
}
_ALLOWED_XLS_MIMES = {
    "application/vnd.ms-excel",
    "application/msexcel",
    "application/x-msexcel",
    "application/octet-stream",
    "",
}
_ALLOWED_PDF_MIMES = {"application/pdf", "application/octet-stream", ""}
_ALLOWED_IMAGE_MIMES = {
    ".png": {"image/png", "application/octet-stream", ""},
    ".jpg": {"image/jpeg", "image/pjpeg", "application/octet-stream", ""},
    ".jpeg": {"image/jpeg", "image/pjpeg", "application/octet-stream", ""},
    ".webp": {"image/webp", "application/octet-stream", ""},
}
_EXPECTED_PIL_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
}
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"PK\x03\x04"
_PDF_MAGIC = b"%PDF-"
_DISALLOWED_CSV_PREFIXES = (b"PK\x03\x04", b"%PDF", b"MZ", b"\x7fELF", _OLE2_MAGIC)


def build_vision_adapter(settings: Settings) -> VisionExtractionAdapter:
    if settings.gemini_api_key.strip():
        return GeminiVisionExtractionAdapter(
            api_key=settings.gemini_api_key.strip(),
            model=settings.gemini_vision_model,
        )
    return UnconfiguredVisionAdapter()


class FileValidationError(ValueError):
    """Actionable error raised when an uploaded file fails safety or format validation."""


def validate_file_payload(
    *,
    filename: str,
    mime_type: str,
    content: bytes,
    settings: Settings,
) -> str:
    """Validate extension, MIME type, file signature, size, and parser limits."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise FileValidationError(
            f"Unsupported file format '{ext or 'unknown'}'. Supported formats: {supported}."
        )

    size = len(content)
    if size == 0:
        raise FileValidationError("File is empty. Upload a non-empty file.")
    if size > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // (1024 * 1024)
        raise FileValidationError(f"File exceeds the {limit_mb} MB per-file upload limit.")

    cleaned_mime = (mime_type or "").split(";", 1)[0].strip().lower()

    if ext == ".xlsx":
        if cleaned_mime not in _ALLOWED_XLSX_MIMES:
            raise FileValidationError(
                f"MIME type '{cleaned_mime}' does not match an .xlsx spreadsheet."
            )
        if content.startswith(_OLE2_MAGIC):
            raise FileValidationError(
                "Encrypted or password-protected Excel files are not supported. "
                "Remove password protection and re-upload."
            )
        if not content.startswith(_ZIP_MAGIC):
            raise FileValidationError("Invalid .xlsx file signature. File appears corrupt.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > settings.max_uncompressed_xlsx_bytes:
                    raise FileValidationError(
                        "Spreadsheet exceeds the maximum safe uncompressed size limit."
                    )
                if "EncryptedPackage" in names or "EncryptionInfo" in names:
                    raise FileValidationError(
                        "Encrypted or password-protected Excel files are not supported."
                    )
                if "xl/workbook.xml" not in names:
                    raise FileValidationError(
                        "Invalid .xlsx structure: missing workbook definition."
                    )
        except FileValidationError:
            raise
        except zipfile.BadZipFile as exc:
            raise FileValidationError(
                "Corrupt .xlsx archive. Please re-save and try again."
            ) from exc

    elif ext == ".xls":
        if cleaned_mime not in _ALLOWED_XLS_MIMES:
            raise FileValidationError(
                f"MIME type '{cleaned_mime}' does not match an .xls spreadsheet."
            )
        if not content.startswith(_OLE2_MAGIC):
            raise FileValidationError("Invalid .xls file signature. File appears corrupt.")
        try:
            wb = xlrd.open_workbook(file_contents=content)
            if wb.nsheets > settings.max_spreadsheet_sheets:
                raise FileValidationError(
                    f"Workbook exceeds the {settings.max_spreadsheet_sheets}-sheet limit."
                )
        except FileValidationError:
            raise
        except xlrd.biffh.XLRDError as exc:
            msg = str(exc).lower()
            if "encrypt" in msg or "password" in msg:
                raise FileValidationError(
                    "Encrypted or password-protected .xls files are not supported."
                ) from exc
            raise FileValidationError("Corrupt or unsupported .xls spreadsheet.") from exc

    elif ext == ".pdf":
        if cleaned_mime not in _ALLOWED_PDF_MIMES:
            raise FileValidationError(f"MIME type '{cleaned_mime}' does not match a .pdf file.")
        if not content.lstrip().startswith(_PDF_MAGIC):
            raise FileValidationError("Invalid .pdf file signature. File appears corrupt.")
        try:
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise FileValidationError("PDF has no pages.")
                if page_count > settings.max_pdf_pages:
                    raise FileValidationError(
                        f"PDF exceeds the {settings.max_pdf_pages}-page limit."
                    )
        except FileValidationError:
            raise
        except PDFPasswordIncorrect as exc:
            raise FileValidationError(
                "Encrypted or password-protected PDF files are not supported."
            ) from exc
        except Exception as exc:
            raise FileValidationError("Corrupt or unreadable PDF file.") from exc

    elif ext in IMAGE_EXTENSIONS:
        if cleaned_mime not in _ALLOWED_IMAGE_MIMES[ext]:
            raise FileValidationError(f"MIME type '{cleaned_mime}' does not match a '{ext}' image.")
        try:
            with Image.open(io.BytesIO(content)) as img:
                if img.format != _EXPECTED_PIL_FORMATS[ext]:
                    raise FileValidationError(
                        f"File contents ({img.format or 'unknown'}) do not match '{ext}' extension."
                    )
                if img.width * img.height > settings.max_image_pixels:
                    raise FileValidationError("Image resolution exceeds safe pixel limits.")
                img.verify()
        except FileValidationError:
            raise
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
            raise FileValidationError(f"Corrupt or unsafe '{ext}' image file.") from exc

    else:
        if cleaned_mime not in _ALLOWED_CSV_MIMES:
            raise FileValidationError(f"MIME type '{cleaned_mime}' does not match a .csv file.")
        if content.startswith(_DISALLOWED_CSV_PREFIXES) or b"\x00" in content[:4096]:
            raise FileValidationError("Invalid .csv content: binary data detected.")
        decoded_text: str | None = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                decoded_text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if decoded_text is None or not decoded_text.strip():
            raise FileValidationError("CSV file contains no readable text rows.")

    return ext


def to_file_out(file_row: SourceFile, storage: StorageAdapter, settings: Settings) -> FileOut:
    token = storage.create_signed_download_token(
        file_id=file_row.id,
        storage_key=file_row.storage_key,
        secret_key=settings.secret_key,
        ttl_seconds=settings.signed_url_ttl_seconds,
    )
    download_url = f"{settings.api_v1_prefix}/files/{file_row.id}/download?token={token}"
    return FileOut(
        id=file_row.id,
        project_id=file_row.project_id,
        original_filename=file_row.original_filename,
        extension=file_row.extension,
        mime_type=file_row.mime_type,
        size_bytes=file_row.size_bytes,
        checksum_sha256=file_row.checksum_sha256,
        status=file_row.status,
        error_message=file_row.error_message,
        created_at=file_row.created_at,
        download_url=download_url,
    )


async def upload_project_files(
    db: Session,
    *,
    project_id: str,
    user_id: str,
    uploads: list[UploadFile],
    storage: StorageAdapter,
    queue: JobQueue,
    settings: Settings,
) -> list[BatchFileResult]:
    project: Project = get_owned_project_or_404(db, project_id=project_id, owner_id=user_id)

    if not uploads:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Select at least one supported file (CSV, XLSX, XLS, PDF, PNG, JPG, JPEG, or WEBP) "
                "to upload."
            ),
        )
    if len(uploads) > settings.max_files_per_batch:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can upload at most {settings.max_files_per_batch} files per batch.",
        )

    existing_count = int(
        db.scalar(select(func.count(SourceFile.id)).where(SourceFile.project_id == project.id)) or 0
    )
    one_minute_ago = utc_now() - timedelta(minutes=1)
    recent_uploads = int(
        db.scalar(
            select(func.count(SourceFile.id)).where(
                SourceFile.uploaded_by_id == user_id,
                SourceFile.created_at >= one_minute_ago,
            )
        )
        or 0
    )
    if recent_uploads >= settings.upload_rate_limit_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Upload rate limit reached. Wait a minute before uploading more files.",
        )

    results: list[BatchFileResult] = []
    accepted_in_batch = 0

    for upload in uploads:
        raw_name = Path(upload.filename or "upload").name
        mime_type = upload.content_type or "application/octet-stream"

        if existing_count + accepted_in_batch >= settings.max_files_per_project:
            results.append(
                BatchFileResult(
                    original_filename=raw_name,
                    accepted=False,
                    error=f"Project file quota ({settings.max_files_per_project}) reached.",
                )
            )
            continue

        content = await upload.read(settings.max_upload_bytes + 1)
        try:
            ext = validate_file_payload(
                filename=raw_name,
                mime_type=mime_type,
                content=content,
                settings=settings,
            )
        except FileValidationError as exc:
            record_audit_event(
                db,
                actor_user_id=user_id,
                action="file.upload_rejected",
                object_type="project",
                object_id=project.id,
                metadata={"filename": raw_name[:120], "reason": str(exc)},
            )
            results.append(
                BatchFileResult(
                    original_filename=raw_name,
                    accepted=False,
                    error=str(exc),
                )
            )
            continue

        file_id = str(uuid4())
        checksum = hashlib.sha256(content).hexdigest()
        storage_key = storage.build_storage_key(project.id, file_id, raw_name)
        storage.put_bytes(storage_key, content)

        source_file = SourceFile(
            id=file_id,
            project_id=project.id,
            uploaded_by_id=user_id,
            original_filename=raw_name[:255],
            extension=ext,
            mime_type=mime_type[:120],
            size_bytes=len(content),
            checksum_sha256=checksum,
            storage_key=storage_key,
            status="queued",
        )
        db.add(source_file)
        db.flush()

        def _extract_job_result(sf: SourceFile = source_file) -> dict[str, object]:
            from app.services.datasets import extract_source_file

            datasets = extract_source_file(
                db,
                source_file=sf,
                storage=storage,
                actor_user_id=user_id,
                vision_adapter=build_vision_adapter(settings),
                max_pdf_pages=settings.max_pdf_pages,
            )
            return {
                "file_id": sf.id,
                "datasets_created": [d.id for d in datasets],
                "file_status": sf.status,
            }

        job = queue.enqueue(
            db,
            user_id=user_id,
            project_id=project.id,
            job_type="file_extraction",
            target_id=source_file.id,
            idempotency_key=f"upload:{source_file.id}",
            handler=_extract_job_result,
        )
        if job.status == "failed" and source_file.status != "failed":
            source_file.status = "failed"
            source_file.error_message = job.error_message
        project.updated_at = utc_now()

        record_audit_event(
            db,
            actor_user_id=user_id,
            action="file.upload",
            object_type="source_file",
            object_id=source_file.id,
            metadata={
                "project_id": project.id,
                "extension": ext,
                "size_bytes": len(content),
                "checksum_sha256": checksum,
            },
        )
        accepted_in_batch += 1
        results.append(
            BatchFileResult(
                original_filename=source_file.original_filename,
                accepted=True,
                file=to_file_out(source_file, storage, settings),
                job_id=job.id,
            )
        )

    db.commit()
    queue.dispatch_committed(db)
    return results


def list_project_files(
    db: Session,
    *,
    project_id: str,
    owner_id: str,
    storage: StorageAdapter,
    settings: Settings,
) -> list[FileOut]:
    get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    rows = db.scalars(
        select(SourceFile)
        .where(SourceFile.project_id == project_id)
        .order_by(SourceFile.created_at.desc())
    ).all()
    return [to_file_out(row, storage, settings) for row in rows]


def get_owned_file_or_404(db: Session, *, file_id: str, owner_id: str) -> SourceFile:
    file_row = db.get(SourceFile, file_id)
    if file_row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found.")
    get_owned_project_or_404(db, project_id=file_row.project_id, owner_id=owner_id)
    return file_row


def reprocess_owned_file(
    db: Session,
    *,
    file_id: str,
    owner_id: str,
    storage: StorageAdapter,
    queue: JobQueue,
    settings: Settings,
) -> FileOut:
    from app.services.datasets import extract_source_file

    file_row = get_owned_file_or_404(db, file_id=file_id, owner_id=owner_id)

    def _run_extract() -> dict[str, object]:
        datasets = extract_source_file(
            db,
            source_file=file_row,
            storage=storage,
            actor_user_id=owner_id,
            vision_adapter=build_vision_adapter(settings),
            max_pdf_pages=settings.max_pdf_pages,
        )
        return {
            "file_id": file_row.id,
            "datasets_created": [d.id for d in datasets],
            "file_status": file_row.status,
        }

    file_row.status = "queued"
    file_row.error_message = None
    db.flush()

    queue.enqueue(
        db,
        user_id=owner_id,
        project_id=file_row.project_id,
        job_type="file_reprocess",
        target_id=file_row.id,
        handler=_run_extract,
    )
    db.commit()
    queue.dispatch_committed(db)
    db.refresh(file_row)
    return to_file_out(file_row, storage, settings)


def delete_owned_file(
    db: Session,
    *,
    file_id: str,
    owner_id: str,
    storage: StorageAdapter,
) -> None:
    """Delete an uploaded source file, its derived datasets/runs, and private stored object."""
    file_row = get_owned_file_or_404(db, file_id=file_id, owner_id=owner_id)
    project = get_owned_project_or_404(db, project_id=file_row.project_id, owner_id=owner_id)
    storage_key = file_row.storage_key
    filename = file_row.original_filename

    datasets = db.scalars(select(Dataset).where(Dataset.source_file_id == file_id)).all()
    deleted_ds_ids = {ds.id for ds in datasets}

    if deleted_ds_ids:
        dashboards = db.scalars(select(Dashboard).where(Dashboard.project_id == project.id)).all()
        for dash in dashboards:
            remaining = [did for did in dash.dataset_ids_json if did not in deleted_ds_ids]
            if not remaining:
                db.delete(dash)
            elif len(remaining) != len(dash.dataset_ids_json):
                dash.dataset_ids_json = remaining
                dash.updated_at = utc_now()

    for ds in datasets:
        db.delete(ds)
    db.flush()

    db.execute(delete(ExtractionRun).where(ExtractionRun.source_file_id == file_id))
    db.delete(file_row)
    project.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="file.delete",
        object_type="source_file",
        object_id=file_id,
        metadata={"project_id": project.id, "filename": filename[:120]},
    )
    db.commit()

    try:
        storage.delete(storage_key)
    except Exception:
        pass
