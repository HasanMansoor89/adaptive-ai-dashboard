from typing import Any, Literal

from pydantic import BaseModel, Field

from app.infra.ai import AllowedAggregation, AllowedChartType
from app.schemas.auth import UtcDatetime

DomainName = Literal["software_pm", "sales", "operations", "generic"]


class DashboardGenerateRequest(BaseModel):
    dataset_id: str | None = None
    domain_override: DomainName | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)


class DashboardQueryRequest(BaseModel):
    dimension_filters: dict[str, str] = Field(default_factory=dict)
    date_field: str | None = None
    date_from: str | None = None
    date_to: str | None = None


class WidgetPatchItem(BaseModel):
    id: str
    title: str | None = Field(default=None, min_length=1, max_length=160)
    chart_type: AllowedChartType | None = None
    dimension: str | None = None
    measure: str | None = None
    aggregation: AllowedAggregation | None = None


class DashboardPatchRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    domain_override: DomainName | None = None
    widgets: list[WidgetPatchItem] | None = None
    remove_widget_ids: list[str] = Field(default_factory=list)
    default_filters: DashboardQueryRequest | None = None


class KpiResultOut(BaseModel):
    id: str
    name: str
    value: float | None
    formatted_value: str
    unit: str
    aggregation: str
    source_fields: list[str]
    definition: str
    row_count_used: int


class ChartPointOut(BaseModel):
    label: str
    value: float


class ChartResultOut(BaseModel):
    id: str
    chart_type: AllowedChartType
    title: str
    dimension: str | None
    measure: str | None
    aggregation: AllowedAggregation
    unit: str
    source_fields: list[str]
    definition: str
    series: list[ChartPointOut] = Field(default_factory=list)
    table_columns: list[str] = Field(default_factory=list)
    table_rows: list[dict[str, Any]] = Field(default_factory=list)
    accessible_summary: str
    empty_reason: str | None = None


class FilterFacetOut(BaseModel):
    field: str
    data_type: str
    values: list[str] = Field(default_factory=list)
    min_date: str | None = None
    max_date: str | None = None


class DashboardViewOut(BaseModel):
    id: str
    project_id: str
    title: str
    domain: str
    domain_confidence: float
    ai_provider: str
    model_version: str
    dataset_ids: list[str]
    mappings_confirmed: bool
    warnings: list[str] = Field(default_factory=list)
    active_row_count: int
    total_row_count: int
    kpis: list[KpiResultOut]
    charts: list[ChartResultOut]
    facets: list[FilterFacetOut]
    applied_filters: DashboardQueryRequest
    summary_text: str
    summary_evidence: list[dict[str, Any]]
    version: int
    created_at: UtcDatetime
    updated_at: UtcDatetime
