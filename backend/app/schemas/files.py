from pydantic import BaseModel

from app.schemas.auth import UtcDatetime


class FileOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    original_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    checksum_sha256: str
    status: str
    error_message: str | None
    created_at: UtcDatetime
    download_url: str | None = None


class BatchFileResult(BaseModel):
    original_filename: str
    accepted: bool
    file: FileOut | None = None
    job_id: str | None = None
    error: str | None = None


class BatchUploadResponse(BaseModel):
    project_id: str
    results: list[BatchFileResult]
