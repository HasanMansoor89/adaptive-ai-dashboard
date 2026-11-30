import io
import re
from collections import defaultdict
from typing import Any
from uuid import uuid4

import openpyxl
from fastapi import HTTPException, status
from openpyxl.styles import Font
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.infra.storage import StorageAdapter
from app.models.entities import Dataset, ExportRecord, Project, SourceFile
from app.schemas.exports import (
    ExcelExportPreviewOut,
    ExcelExportRequest,
    ExportRecordOut,
    SheetPreviewItem,
)
from app.services.audit import record_audit_event
from app.services.projects import get_owned_project_or_404

_INVALID_SHEET_CHARS = re.compile(r"[:\\/?*\[\]]+")
_EXCEL_MAX_ROWS_PER_SHEET = 1_048_575
_TEXT_COMPATIBLE_TYPES = {"string", "status", "identifier"}


def sanitize_sheet_name(raw_name: str, used_names: set[str]) -> str:
    """Enforce Excel's 31-char limit, forbidden character rules, and uniqueness."""
    cleaned = _INVALID_SHEET_CHARS.sub("_", raw_name.strip()) or "Segment"
    base = cleaned[:31].rstrip("'") or "Segment"
    candidate = base
    counter = 2
    while candidate.lower() in {u.lower() for u in used_names}:
        suffix = f" ({counter})"
        candidate = f"{base[: 31 - len(suffix)]}{suffix}"
        counter += 1
    used_names.add(candidate)
    return candidate


def _load_and_validate_datasets(
    db: Session, *, project_id: str, dataset_ids: list[str]
) -> tuple[list[Dataset], list[str], list[str], set[str]]:
    datasets: list[Dataset] = []
    for ds_id in dataset_ids:
        ds = db.get(Dataset, ds_id)
        if ds is None or ds.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dataset '{ds_id}' not found in project.",
            )
        datasets.append(ds)

    warnings: list[str] = []
    if any(not ds.mappings_confirmed for ds in datasets):
        warnings.append("Some selected datasets do not have confirmed schema mappings yet.")

    canonical_sets = [{m.canonical_field for m in ds.mappings} for ds in datasets]
    base_types = {m.canonical_field: m.data_type for m in datasets[0].mappings}
    widened_text_cols: set[str] = set()

    if len(datasets) > 1:
        first_set = canonical_sets[0]
        for ds, other_set in zip(datasets[1:], canonical_sets[1:], strict=True):
            if other_set != first_set:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Incompatible schemas: '{datasets[0].name}' and '{ds.name}' have "
                        "different canonical columns. Align column names in Extraction Review "
                        "before exporting together."
                    ),
                )
            other_types = {m.canonical_field: m.data_type for m in ds.mappings}
            for col, dt1 in base_types.items():
                dt2 = other_types.get(col)
                if dt2 == dt1 or dt2 is None:
                    continue
                if {dt1, dt2} <= _TEXT_COMPATIBLE_TYPES:
                    if col not in widened_text_cols:
                        widened_text_cols.add(col)
                        warnings.append(
                            f"Column '{col}' mixes text subtypes ('{dt1}' and '{dt2}') and will be "
                            "exported as normalized string."
                        )
                    continue
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Incompatible schemas: column '{col}' has data type '{dt1}' in "
                        f"'{datasets[0].name}' and '{dt2}' in '{ds.name}'. Align field types "
                        "in Extraction Review before exporting together."
                    ),
                )

    ordered_cols = [m.canonical_field for m in datasets[0].mappings]
    return datasets, ordered_cols, warnings, widened_text_cols


def _collect_export_rows(
    datasets: list[Dataset],
    *,
    widened_text_cols: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    active_rows: list[dict[str, Any]] = []
    excluded_rows: list[dict[str, Any]] = []
    coerce_cols = widened_text_cols or set()
    for ds in datasets:
        for raw_row in ds.normalized_rows_json:
            if coerce_cols:
                row = dict(raw_row)
                for col in coerce_cols:
                    if row.get(col) is not None:
                        row[col] = str(row[col])
            else:
                row = raw_row
            if row.get("_excluded", False):
                excluded_rows.append(row)
            else:
                active_rows.append(row)
    return active_rows, excluded_rows


def preview_excel_export(
    db: Session, *, project_id: str, owner_id: str, req: ExcelExportRequest
) -> ExcelExportPreviewOut:
    get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    datasets, ordered_cols, warnings, widened_text_cols = _load_and_validate_datasets(
        db, project_id=project_id, dataset_ids=req.dataset_ids
    )
    active_rows, excluded_rows = _collect_export_rows(
        datasets, widened_text_cols=widened_text_cols
    )

    used_names: set[str] = {"Master", "Data Dictionary", "Processing Notes"}
    sheets = [
        SheetPreviewItem(
            sheet_name="Master",
            row_count=len(active_rows),
            description="All compatible active normalized records.",
        )
    ]

    if req.segment_by:
        if req.segment_by not in ordered_cols:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Segmentation field '{req.segment_by}' not found in dataset schema.",
            )
        groups: dict[str, int] = defaultdict(int)
        for row in active_rows:
            val = row.get(req.segment_by)
            key = str(val) if val is not None and str(val) != "" else "Unspecified"
            groups[key] += 1
        for key, count in sorted(groups.items()):
            seg_name = sanitize_sheet_name(key, used_names)
            sheets.append(
                SheetPreviewItem(
                    sheet_name=seg_name,
                    row_count=count,
                    description=f"Filtered subset where {req.segment_by} = {key}.",
                )
            )

    sheets.append(
        SheetPreviewItem(
            sheet_name="Data Dictionary",
            row_count=sum(len(ds.mappings) for ds in datasets),
            description="Canonical field names, data types, and source columns.",
        )
    )
    sheets.append(
        SheetPreviewItem(
            sheet_name="Processing Notes",
            row_count=sum(len(d.transformations_json) for d in datasets),
            description="Transformations, excluded rows, and quality warnings.",
        )
    )
    return ExcelExportPreviewOut(
        sheets=sheets,
        total_active_rows=len(active_rows),
        excluded_rows=len(excluded_rows),
        warnings=warnings,
    )


def to_export_out(
    record: ExportRecord, storage: StorageAdapter, settings: Settings
) -> ExportRecordOut:
    token = storage.create_signed_download_token(
        file_id=record.id,
        storage_key=record.storage_key,
        secret_key=settings.secret_key,
        ttl_seconds=settings.signed_url_ttl_seconds,
    )
    return ExportRecordOut(
        id=record.id,
        project_id=record.project_id,
        output_type=record.output_type,
        filename=record.filename,
        status=record.status,
        parameters=record.parameters_json,
        download_url=f"{settings.api_v1_prefix}/exports/{record.id}/download?token={token}",
        created_at=record.created_at,
    )


def generate_excel_export(
    db: Session,
    *,
    project_id: str,
    owner_id: str,
    req: ExcelExportRequest,
    storage: StorageAdapter,
    settings: Settings,
) -> ExportRecordOut:
    project: Project = get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    datasets, ordered_cols, _, widened_text_cols = _load_and_validate_datasets(
        db, project_id=project_id, dataset_ids=req.dataset_ids
    )
    active_rows, excluded_rows = _collect_export_rows(
        datasets, widened_text_cols=widened_text_cols
    )

    if len(active_rows) > _EXCEL_MAX_ROWS_PER_SHEET:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset exceeds Excel single-worksheet row limit.",
        )
    if req.segment_by and req.segment_by not in ordered_cols:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Segmentation field '{req.segment_by}' not found in dataset schema.",
        )

    wb = openpyxl.Workbook()
    bold_font = Font(bold=True)
    used_names: set[str] = {"Master", "Data Dictionary", "Processing Notes"}

    # 1. Master sheet
    ws_master = wb.active
    assert ws_master is not None
    ws_master.title = "Master"
    master_headers = [*ordered_cols, "source_sheet", "source_row"]
    ws_master.append(master_headers)
    for cell in ws_master[1]:
        cell.font = bold_font
    for row in active_rows:
        ws_master.append(
            [row.get(c) for c in ordered_cols]
            + [row.get("_sheet_name", ""), row.get("_row_index", "")]
        )

    # 2. Optional segmentation sheets
    if req.segment_by:
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in active_rows:
            val = row.get(req.segment_by)
            key = str(val) if val is not None and str(val) != "" else "Unspecified"
            grouped[key].append(row)
        for key in sorted(grouped.keys()):
            sheet_title = sanitize_sheet_name(key, used_names)
            ws_seg = wb.create_sheet(sheet_title)
            ws_seg.append(master_headers)
            for cell in ws_seg[1]:
                cell.font = bold_font
            for row in grouped[key]:
                ws_seg.append(
                    [row.get(c) for c in ordered_cols]
                    + [row.get("_sheet_name", ""), row.get("_row_index", "")]
                )

    # 3. Data Dictionary (include mappings across all selected datasets)
    ws_dict = wb.create_sheet("Data Dictionary")
    ws_dict.append(
        ["Dataset", "Canonical Field", "Source Field", "Data Type", "Overridden", "Rationale"]
    )
    for cell in ws_dict[1]:
        cell.font = bold_font
    for ds in datasets:
        for m in ds.mappings:
            ws_dict.append(
                [
                    ds.name,
                    m.canonical_field,
                    m.source_field,
                    m.data_type,
                    str(m.user_overridden),
                    m.rationale,
                ]
            )

    # 4. Processing Notes
    ws_notes = wb.create_sheet("Processing Notes")
    ws_notes.append(["Category", "Source", "Details"])
    for cell in ws_notes[1]:
        cell.font = bold_font
    ws_notes.append(["Summary", project.name, f"Active rows exported: {len(active_rows)}"])
    ws_notes.append(
        ["Summary", project.name, f"Excluded rows omitted from Master: {len(excluded_rows)}"]
    )

    for ds in datasets:
        src_file = db.get(SourceFile, ds.source_file_id)
        src_label = src_file.original_filename if src_file else ds.name
        for t in ds.transformations_json:
            ws_notes.append(
                ["Transformation", f"{src_label} ({ds.sheet_name})", t.get("details", "")]
            )
        for q in ds.quality_issues:
            ws_notes.append(
                [
                    f"Quality ({q.resolution})",
                    q.source_location,
                    q.description,
                ]
            )

    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    export_id = str(uuid4())
    filename = f"{re.sub(r'[^A-Za-z0-9_-]+', '_', project.name)[:40] or 'export'}_aligned.xlsx"
    storage_key = f"exports/{project.id}/{export_id}/{filename}"
    storage.put_bytes(storage_key, xlsx_bytes)

    record = ExportRecord(
        id=export_id,
        project_id=project.id,
        created_by_id=owner_id,
        output_type="xlsx",
        filename=filename,
        storage_key=storage_key,
        parameters_json={
            "dataset_ids": req.dataset_ids,
            "segment_by": req.segment_by,
            "active_rows": len(active_rows),
            "excluded_rows": len(excluded_rows),
        },
        status="completed",
    )
    db.add(record)
    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="export.xlsx",
        object_type="export",
        object_id=record.id,
        metadata={"project_id": project.id, "active_rows": len(active_rows)},
    )
    db.commit()
    db.refresh(record)
    return to_export_out(record, storage, settings)


def list_project_exports(
    db: Session,
    *,
    project_id: str,
    owner_id: str,
    storage: StorageAdapter,
    settings: Settings,
) -> list[ExportRecordOut]:
    get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    records = db.scalars(
        select(ExportRecord)
        .where(ExportRecord.project_id == project_id)
        .order_by(ExportRecord.created_at.desc())
    ).all()
    return [to_export_out(r, storage, settings) for r in records]
