from collections import defaultdict
from typing import Any

from app.models.entities import Dataset
from app.schemas.dashboards import (
    ChartPointOut,
    ChartResultOut,
    DashboardQueryRequest,
    FilterFacetOut,
    KpiResultOut,
)
from app.services.extraction import parse_number


def _format_number(val: float | None, unit: str) -> str:
    if val is None:
        return "N/A"
    if float(val).is_integer():
        base = f"{int(val):,}"
    else:
        base = f"{val:,.2f}"
    return f"{base} {unit}".strip() if unit else base


def filter_active_rows(
    datasets: list[Dataset], query: DashboardQueryRequest
) -> tuple[list[dict[str, Any]], int]:
    """Return active non-excluded normalized rows matching filters, plus total row count."""
    all_active: list[dict[str, Any]] = []
    for ds in datasets:
        for row in ds.normalized_rows_json:
            if not row.get("_excluded", False):
                all_active.append(row)

    total_active = len(all_active)
    filtered: list[dict[str, Any]] = []
    for row in all_active:
        matched = True
        for field, expected in query.dimension_filters.items():
            if expected == "":
                continue
            cell = row.get(field)
            if cell is None or str(cell) != expected:
                matched = False
                break
        if not matched:
            continue

        if query.date_field and (query.date_from or query.date_to):
            date_val = row.get(query.date_field)
            date_str = str(date_val) if date_val is not None else ""
            if not date_str:
                continue
            if query.date_from and date_str < query.date_from:
                continue
            if query.date_to and date_str > query.date_to:
                continue

        filtered.append(row)

    return filtered, total_active


def build_filter_facets(datasets: list[Dataset]) -> list[FilterFacetOut]:
    """Collect categorical facets and date ranges from normalized rows."""
    if not datasets:
        return []

    field_types: dict[str, str] = {}
    for ds in datasets:
        for m in ds.mappings:
            field_types.setdefault(m.canonical_field, m.data_type)

    active_rows, _ = filter_active_rows(datasets, DashboardQueryRequest())
    facets: list[FilterFacetOut] = []

    for field, dtype in field_types.items():
        if dtype in {"status", "string", "boolean"}:
            distinct = sorted(
                {str(r[field]) for r in active_rows if r.get(field) is not None and str(r[field])}
            )
            if 1 <= len(distinct) <= 25:
                facets.append(FilterFacetOut(field=field, data_type=dtype, values=distinct))
        elif dtype == "date":
            dates = sorted(
                {str(r[field]) for r in active_rows if r.get(field) is not None and str(r[field])}
            )
            if dates:
                facets.append(
                    FilterFacetOut(
                        field=field,
                        data_type=dtype,
                        min_date=dates[0],
                        max_date=dates[-1],
                    )
                )
    return facets


def compute_kpis(rows: list[dict[str, Any]], kpi_specs: list[dict[str, Any]]) -> list[KpiResultOut]:
    """Compute KPI values deterministically from filtered rows."""
    results: list[KpiResultOut] = []
    for spec in kpi_specs:
        agg = str(spec.get("aggregation", "count"))
        src_fields = [str(f) for f in spec.get("source_fields", [])]
        unit = str(spec.get("unit", ""))
        primary_field = src_fields[0] if src_fields else ""

        computed: float | None = None
        used = len(rows)

        if agg == "count":
            if spec.get("name") == "Total Records" or not primary_field:
                computed = float(len(rows))
            else:
                non_null = [r for r in rows if r.get(primary_field) is not None]
                used = len(non_null)
                computed = float(used)
        elif agg == "distinct_count":
            vals = {str(r[primary_field]) for r in rows if r.get(primary_field) is not None}
            used = sum(1 for r in rows if r.get(primary_field) is not None)
            computed = float(len(vals))
        else:
            nums = [n for r in rows if (n := parse_number(r.get(primary_field))) is not None]
            used = len(nums)
            if nums:
                if agg == "sum":
                    computed = round(sum(nums), 4)
                elif agg == "avg":
                    computed = round(sum(nums) / len(nums), 4)
                elif agg == "min":
                    computed = round(min(nums), 4)
                elif agg == "max":
                    computed = round(max(nums), 4)

        results.append(
            KpiResultOut(
                id=str(spec["id"]),
                name=str(spec["name"]),
                value=computed,
                formatted_value=_format_number(computed, unit),
                unit=unit,
                aggregation=agg,
                source_fields=src_fields,
                definition=str(spec.get("definition", "")),
                row_count_used=used,
            )
        )
    return results


def compute_charts(
    rows: list[dict[str, Any]],
    chart_specs: list[dict[str, Any]],
    field_types: dict[str, str],
) -> list[ChartResultOut]:
    """Compute deterministic chart series and accessible summaries."""
    status_fields = [f for f, t in field_types.items() if t == "status"]
    outputs: list[ChartResultOut] = []

    for spec in chart_specs:
        chart_type = spec["chart_type"]
        title = str(spec["title"])
        dimension = spec.get("dimension")
        measure = spec.get("measure")
        aggregation = spec.get("aggregation", "count")
        unit = str(spec.get("unit", ""))
        src_fields = [f for f in (dimension, measure) if f]
        definition = str(spec.get("definition", spec.get("rationale", "")))

        if not rows:
            outputs.append(
                ChartResultOut(
                    id=str(spec["id"]),
                    chart_type=chart_type,
                    title=title,
                    dimension=dimension,
                    measure=measure,
                    aggregation=aggregation,
                    unit=unit,
                    source_fields=src_fields,
                    definition=definition,
                    accessible_summary="No records match the current filters.",
                    empty_reason="No active records available for the selected filters.",
                )
            )
            continue

        if chart_type == "table":
            visible_cols = [k for k in rows[0].keys() if not str(k).startswith("_")][:8]
            table_rows = [{c: r.get(c) for c in visible_cols} for r in rows[:25]]
            outputs.append(
                ChartResultOut(
                    id=str(spec["id"]),
                    chart_type="table",
                    title=title,
                    dimension=dimension,
                    measure=measure,
                    aggregation=aggregation,
                    unit=unit,
                    source_fields=visible_cols,
                    definition=definition,
                    table_columns=visible_cols,
                    table_rows=table_rows,
                    accessible_summary=(
                        f"Showing {len(table_rows)} of {len(rows)} filtered records "
                        f"across {len(visible_cols)} columns."
                    ),
                )
            )
            continue

        if not dimension:
            outputs.append(
                ChartResultOut(
                    id=str(spec["id"]),
                    chart_type=chart_type,
                    title=title,
                    dimension=None,
                    measure=measure,
                    aggregation=aggregation,
                    unit=unit,
                    source_fields=src_fields,
                    definition=definition,
                    accessible_summary="Missing required dimension field.",
                    empty_reason="No dimension field configured for this chart.",
                )
            )
            continue

        if chart_type == "burndown" and measure:
            completed_states = {"done", "completed", "closed", "resolved"}
            status_col = status_fields[0] if status_fields else None
            total_effort = sum(parse_number(r.get(measure)) or 0.0 for r in rows)
            completed_by_date: dict[str, float] = defaultdict(float)
            all_dates: set[str] = set()
            for r in rows:
                d_val = r.get(dimension)
                if d_val is None or str(d_val) == "":
                    continue
                d_str = str(d_val)
                all_dates.add(d_str)
                is_done = (
                    status_col is not None
                    and str(r.get(status_col, "")).strip().lower() in completed_states
                )
                if is_done:
                    completed_by_date[d_str] += parse_number(r.get(measure)) or 0.0

            remaining = total_effort
            series: list[ChartPointOut] = []
            for d_str in sorted(all_dates):
                remaining = max(0.0, round(remaining - completed_by_date[d_str], 4))
                series.append(ChartPointOut(label=d_str, value=remaining))

            summary = (
                f"Burndown starts from {total_effort:g} total effort across {len(series)} date(s), "
                f"ending at {series[-1].value:g} remaining."
                if series
                else "No dated records available for burndown."
            )
            outputs.append(
                ChartResultOut(
                    id=str(spec["id"]),
                    chart_type="burndown",
                    title=title,
                    dimension=dimension,
                    measure=measure,
                    aggregation=aggregation,
                    unit=unit,
                    source_fields=src_fields,
                    definition=definition,
                    series=series,
                    accessible_summary=summary,
                    empty_reason=None if series else "No valid date values for burndown.",
                )
            )
            continue

        grouped_values: dict[str, list[float]] = defaultdict(list)
        grouped_counts: dict[str, int] = defaultdict(int)
        for r in rows:
            dim_val = r.get(dimension)
            label = str(dim_val) if dim_val is not None and str(dim_val) != "" else "(Missing)"
            grouped_counts[label] += 1
            if measure:
                num = parse_number(r.get(measure))
                if num is not None:
                    grouped_values[label].append(num)

        points: list[ChartPointOut] = []
        for label, count in grouped_counts.items():
            if aggregation == "count" or not measure:
                val = float(count)
            else:
                nums = grouped_values.get(label, [])
                if not nums:
                    continue
                if aggregation == "sum":
                    val = round(sum(nums), 4)
                elif aggregation == "avg":
                    val = round(sum(nums) / len(nums), 4)
                elif aggregation == "min":
                    val = round(min(nums), 4)
                elif aggregation == "max":
                    val = round(max(nums), 4)
                else:
                    val = float(len(nums))
            points.append(ChartPointOut(label=label, value=val))

        is_ordered = chart_type in {"line", "area"}
        if is_ordered:
            points.sort(key=lambda p: p.label)
        else:
            points.sort(key=lambda p: p.value, reverse=True)
            if len(points) > 12:
                top = points[:11]
                other_sum = round(sum(p.value for p in points[11:]), 4)
                top.append(ChartPointOut(label="Other", value=other_sum))
                points = top

        if points:
            top_pt = max(points, key=lambda p: p.value)
            summary = f"{len(points)} group(s); highest is '{top_pt.label}' at {top_pt.value:g}."
            empty_reason = None
        else:
            summary = "No numeric values available for the selected measure."
            empty_reason = "No numeric values available for the selected measure."

        outputs.append(
            ChartResultOut(
                id=str(spec["id"]),
                chart_type=chart_type,
                title=title,
                dimension=dimension,
                measure=measure,
                aggregation=aggregation,
                unit=unit,
                source_fields=src_fields,
                definition=definition,
                series=points,
                accessible_summary=summary,
                empty_reason=empty_reason,
            )
        )

    return outputs
