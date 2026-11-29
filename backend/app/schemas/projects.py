from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UtcDatetime

ReportingContext = Literal["project_management", "sales", "operations", "general"]


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    reporting_context: ReportingContext | None = None


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    reporting_context: ReportingContext | None = None
    is_archived: bool | None = None


class ProjectOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    owner_id: str
    name: str
    description: str | None
    reporting_context: str | None
    is_archived: bool
    file_count: int = 0
    created_at: UtcDatetime
    updated_at: UtcDatetime
