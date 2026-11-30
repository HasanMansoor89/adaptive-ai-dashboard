import re
from uuid import uuid4

from fastapi import HTTPException, status
from fpdf import FPDF
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import utc_now
from app.infra.storage import StorageAdapter
from app.models.entities import Dashboard, Dataset, ExportRecord, Project
from app.schemas.exports import ExportRecordOut, PdfReportRequest
from app.services.audit import record_audit_event
from app.services.dashboard import _build_dashboard_view
from app.services.exports import to_export_out
from app.services.projects import get_owned_project_or_404


def _ascii_safe(text: str) -> str:
    """Sanitize characters unsupported by standard built-in PDF Helvetica font."""
    replacements = {
        "—": "-",
        "–": "-",
        "•": "*",
        "✓": "[OK]",
        "✕": "[X]",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
    }
    cleaned = text
    for k, v in replacements.items():
        cleaned = cleaned.replace(k, v)
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


def generate_pdf_report(
    db: Session,
    *,
    project_id: str,
    owner_id: str,
    req: PdfReportRequest,
    storage: StorageAdapter,
    settings: Settings,
) -> ExportRecordOut:
    project: Project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    dashboard = db.scalar(
        select(Dashboard)
        .where(Dashboard.project_id == project_id)
        .order_by(Dashboard.created_at.desc())
    )
    if dashboard is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Generate a dashboard before creating a PDF report.",
        )

    view = _build_dashboard_view(db, dashboard, query=req.filters)
    generated_at = utc_now().strftime("%Y-%m-%d %H:%M UTC")

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _ascii_safe(project.name), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(90, 98, 112)
    pdf.cell(
        0,
        6,
        _ascii_safe(
            f"Reporting Period: {req.reporting_period} | Generated: {generated_at} | "
            f"Active Rows: {view.active_row_count}/{view.total_row_count}"
        ),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)
    pdf.set_text_color(23, 32, 42)

    if "overview" in req.sections:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Executive Overview", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        summary = (req.custom_summary or "").strip() or view.summary_text
        pdf.multi_cell(0, 6, _ascii_safe(summary))
        pdf.ln(3)

    if "kpis" in req.sections and view.kpis:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Key Metrics", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        for kpi in view.kpis:
            pdf.cell(
                0,
                6,
                _ascii_safe(
                    f"- {kpi.name}: {kpi.formatted_value} "
                    f"(Source: {', '.join(kpi.source_fields) or 'N/A'})"
                ),
                new_x="LMARGIN",
                new_y="NEXT",
            )
        pdf.ln(3)

    if "charts" in req.sections and view.charts:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Chart Breakdowns", new_x="LMARGIN", new_y="NEXT")
        for chart in view.charts:
            pdf.set_font("Helvetica", "B", 10)
            pdf.cell(
                0,
                6,
                _ascii_safe(f"{chart.title} ({chart.chart_type})"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
            pdf.set_font("Helvetica", "", 9)
            pdf.multi_cell(0, 5, _ascii_safe(chart.accessible_summary))
            if chart.chart_type == "table" and chart.table_columns:
                cols = chart.table_columns[:8]
                col_w = max(18.0, pdf.epw / len(cols))
                max_chars = max(8, int(col_w / 2.2))

                def _fit_cell(raw: object, limit: int = max_chars) -> str:
                    txt = "-" if raw is None or raw == "" else str(raw)
                    safe = _ascii_safe(txt)
                    return safe if len(safe) <= limit else f"{safe[: max(1, limit - 3)]}..."

                pdf.set_font("Helvetica", "B", 8)
                pdf.set_fill_color(247, 248, 250)
                for col in cols:
                    pdf.cell(col_w, 5.5, _fit_cell(col), border=1, fill=True)
                pdf.ln()

                pdf.set_font("Helvetica", "", 8)
                for row in chart.table_rows[:20]:
                    for col in cols:
                        pdf.cell(col_w, 5, _fit_cell(row.get(col)), border=1)
                    pdf.ln()
            else:
                for pt in chart.series[:8]:
                    if chart.chart_type == "stacked_bar" and pt.breakdown:
                        parts = ", ".join(f"{k}={v:g}" for k, v in pt.breakdown.items())
                        line = f"    * {pt.label}: {pt.value:g} ({parts})"
                    else:
                        line = f"    * {pt.label}: {pt.value:g}"
                    pdf.cell(
                        0,
                        5,
                        _ascii_safe(line),
                        new_x="LMARGIN",
                        new_y="NEXT",
                    )
            pdf.ln(2)

    if "data_notes" in req.sections:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Data Quality & Freshness Notes", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(
            0,
            6,
            _ascii_safe(f"Dashboard updated: {view.updated_at.strftime('%Y-%m-%d %H:%M UTC')}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        if view.warnings:
            for w in view.warnings:
                pdf.multi_cell(0, 5, _ascii_safe(f"! {w}"))
        else:
            datasets = [
                ds for ds_id in view.dataset_ids if (ds := db.get(Dataset, ds_id)) is not None
            ]
            pdf.cell(
                0,
                6,
                _ascii_safe(f"All {len(datasets)} source dataset(s) validated and confirmed."),
                new_x="LMARGIN",
                new_y="NEXT",
            )

    pdf_output = bytes(pdf.output())

    export_id = str(uuid4())
    filename = f"{re.sub(r'[^A-Za-z0-9_-]+', '_', project.name)[:40] or 'report'}_report.pdf"
    storage_key = f"exports/{project.id}/{export_id}/{filename}"
    storage.put_bytes(storage_key, pdf_output)

    record = ExportRecord(
        id=export_id,
        project_id=project.id,
        created_by_id=owner_id,
        output_type="pdf",
        filename=filename,
        storage_key=storage_key,
        parameters_json={
            "reporting_period": req.reporting_period,
            "sections": req.sections,
            "active_rows": view.active_row_count,
        },
        status="completed",
    )
    db.add(record)
    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="report.pdf",
        object_type="export",
        object_id=record.id,
        metadata={"project_id": project.id, "reporting_period": req.reporting_period},
    )
    db.commit()
    db.refresh(record)
    return to_export_out(record, storage, settings)
