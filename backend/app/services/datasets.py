from typing import Any
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.infra.storage import StorageAdapter
from app.infra.vision import (
    UnconfiguredVisionAdapter,
    VisionExtractionAdapter,
    VisionProviderNotConfiguredError,
)
from app.models.entities import (
    Dataset,
    ExtractionRun,
    FieldMapping,
    Project,
    QualityIssue,
    SourceFile,
)
from app.schemas.datasets import (
    DatasetDetailOut,
    DatasetPatchRequest,
    DatasetSummaryOut,
    FieldMappingOut,
    QualityIssueOut,
)
from app.services.audit import record_audit_event
from app.services.data_quality import detect_quality_issues
from app.services.extraction import (
    PARSER_VERSION,
    ExtractedSheet,
    infer_column_type,
    normalize_cell_for_type,
    parse_csv_bytes,
    parse_image_bytes,
    parse_pdf_bytes,
    parse_xls_bytes,
    parse_xlsx_bytes,
    to_canonical_field,
)
from app.services.projects import get_owned_project_or_404


def extract_source_file(
    db: Session,
    *,
    source_file: SourceFile,
    storage: StorageAdapter,
    actor_user_id: str,
    vision_adapter: VisionExtractionAdapter | None = None,
    max_pdf_pages: int | None = None,
) -> list[Dataset]:
    """Run deterministic/vision extraction, normalization, and quality checks on a SourceFile."""
    run = ExtractionRun(
        id=str(uuid4()),
        source_file_id=source_file.id,
        project_id=source_file.project_id,
        parser_version=PARSER_VERSION,
        status="processing",
    )
    db.add(run)
    db.flush()

    active_vision = vision_adapter or UnconfiguredVisionAdapter()

    try:
        raw_bytes = storage.get_bytes(source_file.storage_key)
        sheets: list[ExtractedSheet]
        if source_file.extension == ".csv":
            sheets = [
                ExtractedSheet(sheet_name=sn, headers=hdrs, raw_rows=rows)
                for sn, hdrs, rows in parse_csv_bytes(raw_bytes, source_file.original_filename)
            ]
        elif source_file.extension == ".xlsx":
            sheets = [
                ExtractedSheet(sheet_name=sn, headers=hdrs, raw_rows=rows)
                for sn, hdrs, rows in parse_xlsx_bytes(raw_bytes)
            ]
        elif source_file.extension == ".xls":
            sheets = parse_xls_bytes(raw_bytes)
        elif source_file.extension == ".pdf":
            sheets = parse_pdf_bytes(
                raw_bytes,
                source_file.original_filename,
                vision_adapter=active_vision,
                max_pdf_pages=max_pdf_pages,
            )
        elif source_file.extension in {".png", ".jpg", ".jpeg", ".webp"}:
            sheets = parse_image_bytes(
                raw_bytes,
                source_file.original_filename,
                source_file.mime_type,
                vision_adapter=active_vision,
            )
        else:
            raise ValueError(f"Unsupported extension '{source_file.extension}' for extraction.")

        # Remove prior derived datasets on reprocess (original SourceFile stays intact)
        prior_datasets = db.scalars(
            select(Dataset).where(Dataset.source_file_id == source_file.id)
        ).all()
        for prior in prior_datasets:
            db.delete(prior)
        db.flush()

        created_datasets: list[Dataset] = []
        total_warnings = 0
        any_low_confidence = False

        for sheet in sheets:
            sheet_name = sheet.sheet_name
            raw_columns = sheet.headers
            raw_rows = sheet.raw_rows
            if sheet.low_confidence:
                any_low_confidence = True

            dataset_id = str(uuid4())
            inferred_types: dict[str, str] = {}
            mappings: list[FieldMapping] = []
            canonical_by_source: dict[str, str] = {}
            used_canonical: set[str] = set()

            for col in raw_columns:
                col_values = [row.get(col) for row in raw_rows]
                data_type, confidence, rationale = infer_column_type(col, col_values)
                inferred_types[col] = data_type

                base_canon = to_canonical_field(col)
                canon = base_canon
                suffix = 2
                while canon in used_canonical:
                    canon = f"{base_canon}_{suffix}"
                    suffix += 1
                used_canonical.add(canon)
                canonical_by_source[col] = canon

                mappings.append(
                    FieldMapping(
                        id=str(uuid4()),
                        dataset_id=dataset_id,
                        source_field=col,
                        canonical_field=canon,
                        data_type=data_type,
                        confidence=0.65 if sheet.low_confidence else confidence,
                        user_overridden=False,
                        rationale=rationale,
                    )
                )

            normalized_rows: list[dict[str, Any]] = []
            for raw_row in raw_rows:
                norm_row: dict[str, Any] = {
                    "_row_index": raw_row["_row_index"],
                    "_source_file_id": source_file.id,
                    "_sheet_name": sheet_name,
                    "_excluded": False,
                }
                for col in raw_columns:
                    canon = canonical_by_source[col]
                    norm_row[canon] = normalize_cell_for_type(raw_row.get(col), inferred_types[col])
                normalized_rows.append(norm_row)

            issues = detect_quality_issues(
                dataset_id=dataset_id,
                filename=source_file.original_filename,
                sheet_name=sheet_name,
                raw_columns=raw_columns,
                raw_rows=raw_rows,
                inferred_types=inferred_types,
            )
            for warn in sheet.extra_warnings:
                r_idx = warn.get("row_index")
                c_name = warn.get("column_name")
                issues.append(
                    QualityIssue(
                        id=str(uuid4()),
                        dataset_id=dataset_id,
                        issue_type="low_confidence_ocr",
                        severity="warning",
                        row_index=int(r_idx) if isinstance(r_idx, int) else None,
                        column_name=str(c_name) if c_name else None,
                        source_location=f"{source_file.original_filename}:{sheet_name}"
                        + (f":row {r_idx}" if r_idx else ""),
                        description=str(warn.get("description", "Low-confidence OCR extraction.")),
                        suggested_action="Verify extracted value against the original image/PDF.",
                        suggested_value=None,
                        resolution="open",
                    )
                )
            total_warnings += len(issues)

            transformations = [
                {
                    "timestamp": utc_now().isoformat(),
                    "actor": "system",
                    "action": "initial_extraction",
                    "details": (
                        f"Extracted {len(raw_rows)} row(s) and {len(raw_columns)} column(s) "
                        f"from '{source_file.original_filename}' ({sheet_name})."
                    ),
                }
            ]

            dataset = Dataset(
                id=dataset_id,
                project_id=source_file.project_id,
                source_file_id=source_file.id,
                extraction_run_id=run.id,
                name=f"{source_file.original_filename} — {sheet_name}"
                if len(sheets) > 1
                else source_file.original_filename,
                sheet_name=sheet_name,
                row_count=len(raw_rows),
                raw_columns_json=raw_columns,
                raw_rows_json=raw_rows,
                normalized_rows_json=normalized_rows,
                transformations_json=transformations,
                mappings_confirmed=False,
            )
            db.add(dataset)
            db.flush()
            for m in mappings:
                db.add(m)
            for issue in issues:
                db.add(issue)

            created_datasets.append(dataset)

        run.status = "completed"
        run.warnings_count = total_warnings
        run.completed_at = utc_now()

        source_file.status = (
            "needs_review" if (total_warnings > 0 or any_low_confidence) else "completed"
        )
        source_file.error_message = None

        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="extraction.completed",
            object_type="source_file",
            object_id=source_file.id,
            metadata={
                "datasets_created": len(created_datasets),
                "warnings_count": total_warnings,
            },
        )
        db.flush()
        return created_datasets

    except VisionProviderNotConfiguredError as exc:
        run.status = "needs_review"
        run.error_message = str(exc)[:300]
        run.completed_at = utc_now()
        source_file.status = "needs_review"
        source_file.error_message = str(exc)[:300]
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="extraction.awaiting_ocr_provider",
            object_type="source_file",
            object_id=source_file.id,
        )
        db.flush()
        return []

    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)[:300]
        run.completed_at = utc_now()
        source_file.status = "failed"
        source_file.error_message = str(exc)[:300]
        record_audit_event(
            db,
            actor_user_id=actor_user_id,
            action="extraction.failed",
            object_type="source_file",
            object_id=source_file.id,
            metadata={"error": str(exc)[:200]},
        )
        db.flush()
        raise


def get_owned_dataset_or_404(db: Session, *, dataset_id: str, owner_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dataset not found.")
    get_owned_project_or_404(db, project_id=dataset.project_id, owner_id=owner_id)
    return dataset


def list_project_datasets(
    db: Session, *, project_id: str, owner_id: str
) -> list[DatasetSummaryOut]:
    get_owned_project_or_404(db, project_id=project_id, owner_id=owner_id)
    datasets = db.scalars(
        select(Dataset).where(Dataset.project_id == project_id).order_by(Dataset.created_at.desc())
    ).all()

    out: list[DatasetSummaryOut] = []
    for ds in datasets:
        src = db.get(SourceFile, ds.source_file_id)
        open_count = sum(1 for q in ds.quality_issues if q.resolution == "open")
        out.append(
            DatasetSummaryOut(
                id=ds.id,
                project_id=ds.project_id,
                source_file_id=ds.source_file_id,
                source_filename=src.original_filename if src else ds.name,
                name=ds.name,
                sheet_name=ds.sheet_name,
                row_count=ds.row_count,
                mappings_confirmed=ds.mappings_confirmed,
                open_warnings_count=open_count,
                mappings=[FieldMappingOut.model_validate(m) for m in ds.mappings],
                created_at=ds.created_at,
                updated_at=ds.updated_at,
            )
        )
    return out


def to_dataset_detail_out(db: Session, ds: Dataset) -> DatasetDetailOut:
    src = db.get(SourceFile, ds.source_file_id)
    mappings = [FieldMappingOut.model_validate(m) for m in ds.mappings]
    issues = [QualityIssueOut.model_validate(q) for q in ds.quality_issues]
    return DatasetDetailOut(
        id=ds.id,
        project_id=ds.project_id,
        source_file_id=ds.source_file_id,
        source_filename=src.original_filename if src else ds.name,
        name=ds.name,
        sheet_name=ds.sheet_name,
        row_count=ds.row_count,
        raw_columns=ds.raw_columns_json,
        raw_rows=ds.raw_rows_json,
        normalized_rows=ds.normalized_rows_json,
        transformations=ds.transformations_json,
        mappings_confirmed=ds.mappings_confirmed,
        mappings=mappings,
        quality_issues=issues,
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


def patch_dataset_mappings_and_review(
    db: Session,
    *,
    dataset_id: str,
    owner_id: str,
    patch: DatasetPatchRequest,
) -> DatasetDetailOut:
    ds = get_owned_dataset_or_404(db, dataset_id=dataset_id, owner_id=owner_id)
    mapping_by_id = {m.id: m for m in ds.mappings}
    issue_by_id = {q.id: q for q in ds.quality_issues}

    normalized_rows = [dict(row) for row in ds.normalized_rows_json]
    raw_by_idx = {int(r["_row_index"]): r for r in ds.raw_rows_json}
    transformations = list(ds.transformations_json)
    now_iso = utc_now().isoformat()

    # 1. Column mapping overrides (canonical name and/or data type)
    for item in patch.mappings:
        mapping = mapping_by_id.get(item.mapping_id)
        if mapping is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mapping '{item.mapping_id}' not found on dataset.",
            )
        old_canon = mapping.canonical_field
        old_type = mapping.data_type

        if item.canonical_field is not None:
            new_canon = item.canonical_field.strip()
            if not new_canon:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Canonical field name cannot be blank.",
                )
            if new_canon != old_canon:
                if any(m.canonical_field == new_canon and m.id != mapping.id for m in ds.mappings):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Duplicate canonical field name '{new_canon}'.",
                    )
                for row in normalized_rows:
                    row[new_canon] = row.pop(old_canon, None)
                mapping.canonical_field = new_canon
                mapping.user_overridden = True
                transformations.append(
                    {
                        "timestamp": now_iso,
                        "actor": owner_id,
                        "action": "rename_column",
                        "details": f"Renamed canonical field '{old_canon}' -> '{new_canon}'.",
                    }
                )

        if item.data_type is not None and item.data_type != old_type:
            canon_key = mapping.canonical_field
            for row in normalized_rows:
                row_idx = int(row["_row_index"])
                raw_val = raw_by_idx.get(row_idx, {}).get(mapping.source_field)
                row[canon_key] = normalize_cell_for_type(raw_val, item.data_type)
            mapping.data_type = item.data_type
            mapping.user_overridden = True
            transformations.append(
                {
                    "timestamp": now_iso,
                    "actor": owner_id,
                    "action": "change_type",
                    "details": (
                        f"Changed '{canon_key}' type from '{old_type}' to '{item.data_type}'."
                    ),
                }
            )

    # 2. Explicit normalized cell overrides (raw_rows_json remains untouched)
    mapping_by_canon = {m.canonical_field: m for m in ds.mappings}
    mapping_by_src = {m.source_field: m for m in ds.mappings}
    norm_by_idx = {int(r["_row_index"]): r for r in normalized_rows}

    for cell in patch.cell_overrides:
        target_row = norm_by_idx.get(cell.row_index)
        if target_row is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Row {cell.row_index} not found in dataset.",
            )
        mapped = mapping_by_canon.get(cell.column_key) or mapping_by_src.get(cell.column_key)
        if mapped is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Column '{cell.column_key}' not found in dataset.",
            )
        old_val = target_row.get(mapped.canonical_field)
        new_val = normalize_cell_for_type(cell.value, mapped.data_type)
        target_row[mapped.canonical_field] = new_val
        transformations.append(
            {
                "timestamp": now_iso,
                "actor": owner_id,
                "action": "edit_cell",
                "details": (
                    f"Updated row {cell.row_index} '{mapped.canonical_field}': "
                    f"{old_val!r} -> {new_val!r}."
                ),
            }
        )

    # 3. Quality issue accept/dismiss actions
    for res in patch.issue_resolutions:
        issue = issue_by_id.get(res.issue_id)
        if issue is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quality issue '{res.issue_id}' not found.",
            )
        issue.resolution = res.resolution
        issue.resolved_at = utc_now()

        if res.resolution == "accepted":
            if issue.issue_type == "duplicate_row" and issue.row_index is not None:
                dup_row = norm_by_idx.get(issue.row_index)
                if dup_row is not None:
                    dup_row["_excluded"] = True
                    transformations.append(
                        {
                            "timestamp": now_iso,
                            "actor": owner_id,
                            "action": "exclude_duplicate_row",
                            "details": (
                                f"Marked duplicate row {issue.row_index} excluded from "
                                "normalized output (preserved in raw data)."
                            ),
                        }
                    )
            elif (
                issue.issue_type == "inconsistent_date"
                and issue.row_index is not None
                and issue.column_name is not None
                and issue.suggested_value is not None
            ):
                date_row = norm_by_idx.get(issue.row_index)
                mapped = mapping_by_src.get(issue.column_name)
                if date_row is not None and mapped is not None:
                    date_row[mapped.canonical_field] = issue.suggested_value
                    transformations.append(
                        {
                            "timestamp": now_iso,
                            "actor": owner_id,
                            "action": "standardize_date",
                            "details": (
                                f"Standardized row {issue.row_index} '{mapped.canonical_field}' "
                                f"to {issue.suggested_value}."
                            ),
                        }
                    )

    if patch.confirm_mappings is not None:
        ds.mappings_confirmed = patch.confirm_mappings
        if patch.confirm_mappings:
            transformations.append(
                {
                    "timestamp": now_iso,
                    "actor": owner_id,
                    "action": "confirm_mappings",
                    "details": "User confirmed schema mappings for dashboard and export.",
                }
            )

    ds.normalized_rows_json = normalized_rows
    ds.transformations_json = transformations
    ds.updated_at = utc_now()

    project = db.get(Project, ds.project_id)
    if project is not None:
        project.updated_at = utc_now()

    record_audit_event(
        db,
        actor_user_id=owner_id,
        action="dataset.mappings_updated",
        object_type="dataset",
        object_id=ds.id,
        metadata={
            "mappings_confirmed": ds.mappings_confirmed,
            "mapping_edits": len(patch.mappings),
            "cell_edits": len(patch.cell_overrides),
            "issue_resolutions": len(patch.issue_resolutions),
        },
    )
    db.commit()
    db.refresh(ds)
    return to_dataset_detail_out(db, ds)
