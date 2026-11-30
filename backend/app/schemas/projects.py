from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, Field

from app.schemas.auth import UtcDatetime

_REPORTING_CONTEXT_ALIASES: dict[str, str] = {
    "project_management": "project_management",
    "software_pm": "project_management",
    "sales": "sales",
    "operations": "operations",
    "general": "general",
    "generic": "general",
}


def normalize_reporting_context(value: Any) -> Any:
    """Normalize project/dashboard domain aliases to canonical ReportingContext literals."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip().lower()
        return _REPORTING_CONTEXT_ALIASES.get(cleaned, cleaned)
    return value


ReportingContext = Annotated[
    Literal["project_management", "sales", "operations", "general"],
    BeforeValidator(normalize_reporting_context),
]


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
