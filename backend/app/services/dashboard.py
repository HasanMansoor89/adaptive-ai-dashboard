from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.infra.ai import AIAdapter, AllowedFieldType, DatasetSchemaInput, DeterministicAIAdapter
from app.models.entities import Dashboard, Dataset, Project
from app.schemas.dashboards import (
    DashboardGenerateRequest,
    DashboardPatchRequest,
    DashboardQueryRequest,
    DashboardViewOut,
    normalize_domain_name,
)
from app.services.analytics import (
    build_filter_facets,
    compute_charts,
    compute_kpis,
    filter_active_rows,
)
from app.services.audit import record_audit_event
from app.services.projects import get_owned_project_or_404


def _collect_project_datasets(
    db: Session, *, project_id: str, dataset_id: str | None = None
) -> list[Dataset]:
    if dataset_id is not None:
        ds = db.get(Dataset, dataset_id)
        if ds is None or ds.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found in project."
            )
        return [ds]

    datasets = list(
        db.scalars(
            select(Dataset)
            .where(Dataset.project_id == project_id)
            .order_by(Dataset.created_at.asc())
        ).all()
    )
    eligible = [ds for ds in datasets if ds.mappings]
    if not eligible:
        eligible = datasets
    if not eligible:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload and extract at least one spreadsheet before generating a dashboard.",
        )
    return eligible


def _build_dashboard_view(
    db: Session,
    dashboard: Dashboard,
    query: DashboardQueryRequest | None = None,
) -> DashboardViewOut:
    datasets = [
        ds for ds_id in dashboard.dataset_ids_json if (ds := db.get(Dataset, ds_id)) is not None
    ]
    active_query = query or DashboardQueryRequest.model_validate(dashboard.filters_json or {})
    filtered_rows, total_active = filter_active_rows(datasets, active_query)

    field_types: dict[str, str] = {}
    for ds in datasets:
        for m in ds.mappings:
            field_types[m.canonical_field] = m.data_type

    kpi_specs = [w for w in dashboard.widgets_json if w.get("kind") == "kpi"]
    chart_specs = [w for w in dashboard.widgets_json if w.get("kind") == "chart"]

    kpis = compute_kpis(filtered_rows, kpi_specs)
    charts = compute_charts(filtered_rows, chart_specs, field_types)
    facets = build_filter_facets(datasets)

    mappings_confirmed = bool(datasets) and all(ds.mappings_confirmed for ds in datasets)
    warnings: list[str] = []
    if not mappings_confirmed:
        warnings.append(
            "Schema mappings have not been confirmed yet. Review Extraction Review before sharing."
        )
    open_issues = sum(1 for ds in datasets for q in ds.quality_issues if q.resolution == "open")
    if open_issues > 0:
        warnings.append(f"{open_issues} open data-quality warning(s) remain in source data.")

    evidence = [
        {
            "metric_name": k.name,
            "source_fields": k.source_fields,
            "computed_value": k.formatted_value,
        }
        for k in kpis
    ]
    summary_text = (
        f"Showing {len(filtered_rows)} of {total_active} active record(s) under domain "
        f"'{dashboard.domain}'."
    )
    if kpis:
        kpi_highlights = "; ".join(f"{k.name}: {k.formatted_value}" for k in kpis[:3])
        summary_text = f"{summary_text} Key metrics — {kpi_highlights}."

    return DashboardViewOut(
        id=dashboard.id,
        project_id=dashboard.project_id,
        title=dashboard.title,
        domain=dashboard.domain,
        domain_confidence=dashboard.domain_confidence,
        ai_provider=dashboard.ai_provider,
        model_version=dashboard.model_version,
        dataset_ids=dashboard.dataset_ids_json,
        mappings_confirmed=mappings_confirmed,
        warnings=warnings,
        active_row_count=len(filtered_rows),
        total_row_count=total_active,
        kpis=kpis,
        charts=charts,
        facets=facets,
        applied_filters=active_query,
        summary_text=summary_text,
        summary_evidence=evidence,
        version=dashboard.version,
        created_at=dashboard.created_at,
        updated_at=dashboard.updated_at,
    )


def generate_project_dashboard(
    db: Session,
    *,
    project_id: str,
    owner_id: str,
    request: DashboardGenerateRequest,
    ai_adapter: AIAdapter | None = None,
) -> DashboardViewOut:
    project: Project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    datasets = _collect_project_datasets(db, project_id=project_id, dataset_id=request.dataset_id)

    canonical_cols: list[str] = []
    seen_cols: set[str] = set()
    inferred_types: dict[str, AllowedFieldType] = {}
    for ds in datasets:
        for m in ds.mappings:
            if m.canonical_field not in seen_cols:
                seen_cols.add(m.canonical_field)
                canonical_cols.append(m.canonical_field)
                inferred_types[m.canonical_field] = m.data_type  # type: ignore[assignment]

    default_domain = normalize_domain_name(project.reporting_context)
    preferred_domain = request.domain_override or default_domain
    schema_input = DatasetSchemaInput(
        columns=canonical_cols,
        inferred_types=inferred_types,
        sample_count=sum(d.row_count for d in datasets),
        preferred_domain=preferred_domain,
    )

    adapter = ai_adapter or DeterministicAIAdapter()
    proposal = adapter.propose_domain_and_dashboard(schema_input)

    widgets: list[dict[str, Any]] = []
    for metric in proposal.metrics:
        widgets.append(
            {
                "id": str(uuid4()),
                "kind": "kpi",
                "name": metric.name,
                "source_fields": metric.source_fields,
                "aggregation": metric.aggregation,
                "formula_op": metric.formula_op,
                "unit": metric.unit,
                "definition": metric.definition,
            }
        )
    for chart in proposal.charts:
        widgets.append(
            {
                "id": str(uuid4()),
                "kind": "chart",
                "chart_type": chart.chart_type,
                "title": chart.title,
                "dimension": chart.dimension,
                "measure": chart.measure,
                "aggregation": chart.aggregation,
                "unit": "",
                "definition": chart.rationale,
            }
        )

    dashboard = Dashboard(
        id=str(uuid4()),
        project_id=project.id,
        title=request.title or f"{project.name} Dashboard",
        domain=proposal.domain,
        domain_confidence=proposal.confidence,
        ai_provider=adapter.provider_name,
        model_version=adapter.model_version,
        dataset_ids_json=[d.id for d in datasets],
        widgets_json=widgets,
        filters_json=DashboardQueryRequest().model_dump(),
        summary_json=proposal.summary.model_dump(),
        version=1,
    )
    db.add(dashboard)
    project.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="dashboard.generate",
        object_type="dashboard",
        object_id=dashboard.id,
        metadata={
            "project_id": project.id,
            "domain": dashboard.domain,
            "ai_provider": adapter.provider_name,
        },
    )
    db.commit()
    db.refresh(dashboard)
    return _build_dashboard_view(db, dashboard)


def get_owned_dashboard_or_404(db: Session, *, dashboard_id: str, owner_id: str) -> Dashboard:
    dashboard = db.get(Dashboard, dashboard_id)
    if dashboard is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found.")
    get_owned_project_or_404(db, project_id=dashboard.project_id, owner_id=owner_id)
    return dashboard


def get_latest_project_dashboard(
    db: Session, *, project_id: str, owner_id: str
) -> DashboardViewOut | None:
    get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    dashboard = db.scalar(
        select(Dashboard)
        .where(Dashboard.project_id == project_id)
        .order_by(Dashboard.created_at.desc())
    )
    if dashboard is None:
        return None
    return _build_dashboard_view(db, dashboard)


def query_dashboard(
    db: Session, *, dashboard_id: str, owner_id: str, query: DashboardQueryRequest
) -> DashboardViewOut:
    dashboard = get_owned_dashboard_or_404(db, dashboard_id=dashboard_id, owner_id=owner_id)
    return _build_dashboard_view(db, dashboard, query=query)


def patch_dashboard(
    db: Session, *, dashboard_id: str, owner_id: str, patch: DashboardPatchRequest
) -> DashboardViewOut:
    dashboard = get_owned_dashboard_or_404(db, dashboard_id=dashboard_id, owner_id=owner_id)

    if patch.title is not None:
        dashboard.title = patch.title.strip()
    if patch.domain_override is not None:
        dashboard.domain = patch.domain_override
        dashboard.domain_confidence = 1.0
    if patch.default_filters is not None:
        dashboard.filters_json = patch.default_filters.model_dump()

    widgets = [dict(w) for w in dashboard.widgets_json]
    if patch.remove_widget_ids:
        remove_set = set(patch.remove_widget_ids)
        widgets = [w for w in widgets if w.get("id") not in remove_set]

    if patch.widgets:
        by_id = {w["id"]: w for w in widgets}
        for item in patch.widgets:
            target = by_id.get(item.id)
            if target is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Widget '{item.id}' not found on dashboard.",
                )
            if item.title is not None:
                target["title"] = item.title.strip()
            if item.chart_type is not None:
                target["chart_type"] = item.chart_type
            if item.dimension is not None:
                target["dimension"] = item.dimension
            if item.measure is not None:
                target["measure"] = item.measure
            if item.aggregation is not None:
                target["aggregation"] = item.aggregation
            if item.stack_by is not None:
                target["stack_by"] = item.stack_by

    dashboard.widgets_json = widgets
    dashboard.version += 1
    dashboard.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="dashboard.update",
        object_type="dashboard",
        object_id=dashboard.id,
        metadata={"version": dashboard.version},
    )
    db.commit()
    db.refresh(dashboard)
    return _build_dashboard_view(db, dashboard)
