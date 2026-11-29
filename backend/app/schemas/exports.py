from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UtcDatetime
from app.schemas.dashboards import DashboardQueryRequest


class ExcelExportRequest(BaseModel):
    dataset_ids: list[str] = Field(min_length=1)
    segment_by: str | None = None


class SheetPreviewItem(BaseModel):
    sheet_name: str
    row_count: int
    description: str


class ExcelExportPreviewOut(BaseModel):
    sheets: list[SheetPreviewItem]
    total_active_rows: int
    excluded_rows: int
    warnings: list[str] = Field(default_factory=list)


ReportSection = Literal["overview", "kpis", "charts", "data_notes"]


def _default_sections() -> list[ReportSection]:
    return ["overview", "kpis", "charts", "data_notes"]


class PdfReportRequest(BaseModel):
    reporting_period: str = Field(default="Current period", min_length=1, max_length=120)
    sections: list[ReportSection] = Field(
        default_factory=_default_sections,
        min_length=1,
    )
    custom_summary: str | None = Field(default=None, max_length=4000)
    filters: DashboardQueryRequest = Field(default_factory=DashboardQueryRequest)


class ExportRecordOut(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    output_type: str
    filename: str
    status: str
    parameters: dict[str, object]
    download_url: str
    created_at: UtcDatetime
