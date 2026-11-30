from typing import Any, Literal

from pydantic import BaseModel, Field

from app.infra.ai import AllowedFieldType
from app.schemas.auth import UtcDatetime


class FieldMappingOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    source_field: str
    canonical_field: str
    data_type: str
    confidence: float
    user_overridden: bool
    rationale: str


class QualityIssueOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    issue_type: str
    severity: str
    row_index: int | None
    column_name: str | None
    source_location: str
    description: str
    suggested_action: str
    suggested_value: str | None
    resolution: str
    resolved_at: UtcDatetime | None


class DatasetSummaryOut(BaseModel):
    id: str
    project_id: str
    source_file_id: str
    source_filename: str
    name: str
    sheet_name: str
    row_count: int
    mappings_confirmed: bool
    open_warnings_count: int
    mappings: list[FieldMappingOut] = Field(default_factory=list)
    created_at: UtcDatetime
    updated_at: UtcDatetime


class DatasetDetailOut(BaseModel):
    id: str
    project_id: str
    source_file_id: str
    source_filename: str
    name: str
    sheet_name: str
    row_count: int
    raw_columns: list[str]
    raw_rows: list[dict[str, Any]]
    normalized_rows: list[dict[str, Any]]
    transformations: list[dict[str, Any]]
    mappings_confirmed: bool
    mappings: list[FieldMappingOut]
    quality_issues: list[QualityIssueOut]
    created_at: UtcDatetime
    updated_at: UtcDatetime


class MappingOverrideItem(BaseModel):
    mapping_id: str
    canonical_field: str | None = Field(default=None, min_length=1, max_length=160)
    data_type: AllowedFieldType | None = None


class CellOverrideItem(BaseModel):
    row_index: int = Field(ge=1)
    column_key: str = Field(min_length=1, max_length=160)
    value: Any


class IssueResolutionItem(BaseModel):
    issue_id: str
    resolution: Literal["accepted", "dismissed"]


class DatasetPatchRequest(BaseModel):
    mappings: list[MappingOverrideItem] = Field(default_factory=list)
    cell_overrides: list[CellOverrideItem] = Field(default_factory=list)
    issue_resolutions: list[IssueResolutionItem] = Field(default_factory=list)
    confirm_mappings: bool | None = None
