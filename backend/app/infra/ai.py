from typing import Literal, Protocol

from pydantic import BaseModel, Field, model_validator

AllowedFieldType = Literal["string", "number", "date", "boolean", "status", "identifier"]
AllowedAggregation = Literal["sum", "avg", "count", "distinct_count", "min", "max"]
AllowedFormulaOp = Literal["sum", "avg", "count", "distinct_count", "min", "max", "ratio"]
AllowedChartType = Literal[
    "bar", "line", "pie", "donut", "stacked_bar", "area", "funnel", "table", "burndown"
]

NUMERIC_AGGREGATIONS: set[str] = {"sum", "avg", "min", "max"}


class FieldProposal(BaseModel):
    source_field: str
    canonical_field: str
    data_type: AllowedFieldType
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str


class MetricProposal(BaseModel):
    name: str
    source_fields: list[str] = Field(min_length=1)
    aggregation: AllowedAggregation
    formula_op: AllowedFormulaOp
    unit: str = ""
    definition: str


class ChartProposal(BaseModel):
    chart_type: AllowedChartType
    title: str
    dimension: str | None = None
    measure: str | None = None
    aggregation: AllowedAggregation = "count"
    rationale: str


class EvidenceReference(BaseModel):
    metric_name: str
    source_fields: list[str]
    computed_value: str


class SummaryProposal(BaseModel):
    text: str
    evidence: list[EvidenceReference] = Field(default_factory=list)


class DomainProposalOutput(BaseModel):
    """Strict AI output contract per gemini.md Section 9."""

    domain: Literal["software_pm", "sales", "operations", "generic"]
    confidence: float = Field(ge=0.0, le=1.0)
    fields: list[FieldProposal]
    metrics: list[MetricProposal]
    charts: list[ChartProposal]
    summary: SummaryProposal

    @model_validator(mode="after")
    def validate_semantics(self) -> DomainProposalOutput:
        field_types = {f.source_field: f.data_type for f in self.fields}
        valid_fields = set(field_types.keys())

        for metric in self.metrics:
            for src in metric.source_fields:
                if src not in valid_fields:
                    raise ValueError(f"Metric '{metric.name}' references unknown field '{src}'.")
                if metric.aggregation in NUMERIC_AGGREGATIONS and field_types[src] not in {
                    "number",
                    "date",
                }:
                    raise ValueError(
                        f"Aggregation '{metric.aggregation}' incompatible with field '{src}' "
                        f"of type '{field_types[src]}'."
                    )

        for chart in self.charts:
            if chart.dimension and chart.dimension not in valid_fields:
                raise ValueError(
                    f"Chart '{chart.title}' references unknown dimension '{chart.dimension}'."
                )
            if chart.measure and chart.measure not in valid_fields:
                raise ValueError(
                    f"Chart '{chart.title}' references unknown measure '{chart.measure}'."
                )
            if chart.chart_type == "line" and chart.dimension:
                if field_types[chart.dimension] not in {"date", "number"}:
                    raise ValueError(
                        f"Line chart '{chart.title}' requires an ordered date/number dimension."
                    )
            if chart.measure and chart.aggregation in NUMERIC_AGGREGATIONS:
                if field_types[chart.measure] not in {"number", "date"}:
                    raise ValueError(
                        f"Chart '{chart.title}' uses numeric aggregation '{chart.aggregation}' "
                        f"on non-numeric measure '{chart.measure}'."
                    )

        metric_names = {m.name for m in self.metrics}
        for ev in self.summary.evidence:
            if ev.metric_name not in metric_names:
                raise ValueError(f"Summary evidence references unknown metric '{ev.metric_name}'.")
            for src in ev.source_fields:
                if src not in valid_fields:
                    raise ValueError(f"Summary evidence references unknown field '{src}'.")

        return self


class DatasetSchemaInput(BaseModel):
    columns: list[str]
    inferred_types: dict[str, AllowedFieldType]
    sample_count: int = Field(ge=0)
    preferred_domain: Literal["software_pm", "sales", "operations", "generic"] | None = None


class AIAdapter(Protocol):
    """Provider-agnostic AI adapter interface (deterministic or multimodal LLM)."""

    provider_name: str
    model_version: str

    def propose_domain_and_dashboard(self, schema: DatasetSchemaInput) -> DomainProposalOutput: ...


class DeterministicAIAdapter:
    """Rule-based deterministic adapter conforming to strict AI output contracts."""

    provider_name = "deterministic"
    model_version = "rules-v1"

    _PM_KEYWORDS = {
        "sprint",
        "epic",
        "story",
        "ticket",
        "blocker",
        "assignee",
        "priority",
        "points",
    }
    _SALES_KEYWORDS = {"revenue", "deal", "pipeline", "customer", "lead", "amount", "quota"}
    _OPS_KEYWORDS = {"inventory", "warehouse", "sla", "shipment", "incident", "uptime", "region"}

    def propose_domain_and_dashboard(self, schema: DatasetSchemaInput) -> DomainProposalOutput:
        lower_cols = {c: c.lower().strip() for c in schema.columns}
        joined_tokens = {
            tok for name in lower_cols.values() for tok in name.replace("_", " ").split()
        }

        pm_hits = len(joined_tokens & self._PM_KEYWORDS)
        sales_hits = len(joined_tokens & self._SALES_KEYWORDS)
        ops_hits = len(joined_tokens & self._OPS_KEYWORDS)

        domain: Literal["software_pm", "sales", "operations", "generic"] = "generic"
        confidence = 0.55
        if schema.preferred_domain is not None:
            domain = schema.preferred_domain
            confidence = 1.0
        elif pm_hits >= max(sales_hits, ops_hits, 1):
            domain = "software_pm"
            confidence = min(0.92, 0.6 + 0.1 * pm_hits)
        elif sales_hits >= max(pm_hits, ops_hits, 1):
            domain = "sales"
            confidence = min(0.92, 0.6 + 0.1 * sales_hits)
        elif ops_hits >= max(pm_hits, sales_hits, 1):
            domain = "operations"
            confidence = min(0.92, 0.6 + 0.1 * ops_hits)

        fields = [
            FieldProposal(
                source_field=col,
                canonical_field=lower_cols[col].replace(" ", "_"),
                data_type=schema.inferred_types.get(col, "string"),
                confidence=0.85,
                rationale="Matched deterministic column name and sample value type.",
            )
            for col in schema.columns
        ]

        numeric_cols = [f.source_field for f in fields if f.data_type == "number"]
        date_cols = [f.source_field for f in fields if f.data_type == "date"]
        status_cols = [f.source_field for f in fields if f.data_type == "status"]
        cat_cols = [f.source_field for f in fields if f.data_type in {"status", "string"}]

        metrics: list[MetricProposal] = []
        if fields:
            metrics.append(
                MetricProposal(
                    name="Total Records",
                    source_fields=[fields[0].source_field],
                    aggregation="count",
                    formula_op="count",
                    unit="rows",
                    definition=f"Count of normalized rows using '{fields[0].source_field}'.",
                )
            )
        if numeric_cols:
            first_num = numeric_cols[0]
            metrics.append(
                MetricProposal(
                    name=f"Total {first_num}",
                    source_fields=[first_num],
                    aggregation="sum",
                    formula_op="sum",
                    unit="",
                    definition=f"Deterministic sum of '{first_num}'.",
                )
            )
            metrics.append(
                MetricProposal(
                    name=f"Average {first_num}",
                    source_fields=[first_num],
                    aggregation="avg",
                    formula_op="avg",
                    unit="",
                    definition=f"Deterministic mean of '{first_num}'.",
                )
            )
        if status_cols:
            metrics.append(
                MetricProposal(
                    name=f"Distinct {status_cols[0]}",
                    source_fields=[status_cols[0]],
                    aggregation="distinct_count",
                    formula_op="distinct_count",
                    unit="categories",
                    definition=f"Count of distinct values in '{status_cols[0]}'.",
                )
            )

        charts: list[ChartProposal] = []
        if cat_cols:
            charts.append(
                ChartProposal(
                    chart_type="bar",
                    title=f"{numeric_cols[0] if numeric_cols else 'Records'} by {cat_cols[0]}",
                    dimension=cat_cols[0],
                    measure=numeric_cols[0] if numeric_cols else None,
                    aggregation="sum" if numeric_cols else "count",
                    rationale="Categorical breakdown detected.",
                )
            )
        if status_cols or len(cat_cols) > 1:
            split_col = status_cols[0] if status_cols else cat_cols[1]
            charts.append(
                ChartProposal(
                    chart_type="donut",
                    title=f"Share by {split_col}",
                    dimension=split_col,
                    measure=None,
                    aggregation="count",
                    rationale="Proportional status/category share.",
                )
            )
        if date_cols:
            if domain == "software_pm" and status_cols and numeric_cols:
                charts.append(
                    ChartProposal(
                        chart_type="burndown",
                        title=f"Remaining effort over {date_cols[0]}",
                        dimension=date_cols[0],
                        measure=numeric_cols[0],
                        aggregation="sum",
                        rationale="Date, status, and effort fields support burndown tracking.",
                    )
                )
            else:
                charts.append(
                    ChartProposal(
                        chart_type="line",
                        title=f"Trend over {date_cols[0]}",
                        dimension=date_cols[0],
                        measure=numeric_cols[0] if numeric_cols else None,
                        aggregation="sum" if numeric_cols else "count",
                        rationale="Ordered date field supports time-series trend.",
                    )
                )
        if fields:
            charts.append(
                ChartProposal(
                    chart_type="table",
                    title="Detailed records",
                    dimension=cat_cols[0] if cat_cols else fields[0].source_field,
                    measure=numeric_cols[0] if numeric_cols else None,
                    aggregation="sum" if numeric_cols else "count",
                    rationale="Tabular breakdown for row-level verification.",
                )
            )

        summary = SummaryProposal(
            text=(
                f"Deterministic schema review identified {len(fields)} columns across "
                f"{schema.sample_count} sample rows (domain: {domain})."
            ),
            evidence=[],
        )

        return DomainProposalOutput(
            domain=domain,
            confidence=confidence,
            fields=fields,
            metrics=metrics,
            charts=charts,
            summary=summary,
        )
