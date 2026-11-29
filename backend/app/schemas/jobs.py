from typing import Any

from pydantic import BaseModel

from app.schemas.auth import UtcDatetime


class JobOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    job_type: str
    target_id: str
    status: str
    correlation_id: str
    result_json: dict[str, Any] | None
    error_message: str | None
    created_at: UtcDatetime
    started_at: UtcDatetime | None
    completed_at: UtcDatetime | None
