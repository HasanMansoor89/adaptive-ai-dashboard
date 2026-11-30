import csv
import io
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import openpyxl
import pdfplumber
import xlrd

from app.core.config import get_settings
from app.infra.ai import AllowedFieldType
from app.infra.vision import (
    UnconfiguredVisionAdapter,
    VisionExtractionAdapter,
    VisionProviderNotConfiguredError,
)

PARSER_VERSION = "multiformat-v2"


@dataclass
class ExtractedSheet:
    sheet_name: str
    headers: list[str]
    raw_rows: list[dict[str, Any]]
    extra_warnings: list[dict[str, Any]] = field(default_factory=list)
    low_confidence: bool = False


_DATE_FORMATS = (
    ("%Y-%m-%d", "iso"),
    ("%Y/%m/%d", "slash_ymd"),
    ("%m/%d/%Y", "us_slash"),
    ("%d/%m/%Y", "eu_slash"),
    ("%m-%d-%Y", "us_dash"),
    ("%d-%m-%Y", "eu_dash"),
    ("%b %d, %Y", "month_name"),
    ("%Y-%m-%d %H:%M:%S", "iso_dt"),
)

_STATUS_VALUES = {
    "done",
    "completed",
    "in progress",
    "in_progress",
    "todo",
    "to do",
    "blocked",
    "open",
    "closed",
    "pending",
    "won",
    "lost",
    "active",
    "delayed",
    "at risk",
}


def _clean_cell_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        if value.is_integer():
            return int(value)
        return round(value, 6)
    if isinstance(value, bool):
        return value
    text = str(value).strip()
    return text if text != "" else None


def _make_unique_headers(raw_headers: list[Any]) -> tuple[list[str], bool]:
    """Build deterministic unique column names and flag unnamed/messy header issues."""
    seen: dict[str, int] = {}
    headers: list[str] = []
    has_unnamed = False

    for idx, val in enumerate(raw_headers, start=1):
        text = str(val).strip() if val is not None else ""
        if not text or text.lower().startswith("unnamed:"):
            has_unnamed = True
            base = f"column_{idx}"
        else:
            base = text

        count = seen.get(base, 0) + 1
        seen[base] = count
        headers.append(base if count == 1 else f"{base}_{count}")

    return headers, has_unnamed


def to_canonical_field(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", name.strip().lower()).strip("_")
    return cleaned or "field"


def parse_csv_bytes(
    content: bytes, filename: str
) -> list[tuple[str, list[str], list[dict[str, Any]]]]:
    """Parse CSV bytes into a single sheet-like table preserving raw cell values."""
    text: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Unable to decode CSV text encoding.")

    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    reader = csv.reader(io.StringIO(text), dialect)
    all_rows = [row for row in reader if any(str(cell).strip() != "" for cell in row)]
    if not all_rows:
        raise ValueError("CSV contains no data rows.")

    headers, _ = _make_unique_headers(all_rows[0])
    width = len(headers)
    raw_rows: list[dict[str, Any]] = []
    for row_idx, row in enumerate(all_rows[1:], start=2):
        padded = list(row) + [None] * max(0, width - len(row))
        record: dict[str, Any] = {"_row_index": row_idx}
        for col, cell in zip(headers, padded[:width], strict=True):
            record[col] = _clean_cell_value(cell)
        raw_rows.append(record)

    sheet_name = filename.rsplit(".", 1)[0][:100] or "Sheet1"
    return [(sheet_name, headers, raw_rows)]


def parse_xlsx_bytes(content: bytes) -> list[tuple[str, list[str], list[dict[str, Any]]]]:
    """Parse each non-empty worksheet independently preserving sheet names."""
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheets: list[tuple[str, list[str], list[dict[str, Any]]]] = []
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            non_empty: list[tuple[int, list[Any]]] = []
            for excel_row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
                values = list(row)
                if any(v is not None and str(v).strip() != "" for v in values):
                    non_empty.append((excel_row_idx, values))

            if not non_empty:
                continue

            _, header_values = non_empty[0]
            # Trim trailing all-empty columns from header row
            while header_values and (
                header_values[-1] is None or str(header_values[-1]).strip() == ""
            ):
                header_values.pop()
            if not header_values:
                continue

            headers, _ = _make_unique_headers(header_values)
            width = len(headers)
            raw_rows: list[dict[str, Any]] = []
            for excel_row_idx, values in non_empty[1:]:
                padded = list(values) + [None] * max(0, width - len(values))
                record: dict[str, Any] = {"_row_index": excel_row_idx}
                for col, cell in zip(headers, padded[:width], strict=True):
                    record[col] = _clean_cell_value(cell)
                raw_rows.append(record)

            sheets.append((sheet_name, headers, raw_rows))
    finally:
        wb.close()

    if not sheets:
        raise ValueError("Workbook contains no non-empty sheets.")
    return sheets


def parse_xls_bytes(content: bytes) -> list[ExtractedSheet]:
    """Parse legacy .xls binary workbook sheets independently using xlrd."""
    wb = xlrd.open_workbook(file_contents=content)
    sheets: list[ExtractedSheet] = []
    for sheet_idx in range(wb.nsheets):
        ws = wb.sheet_by_index(sheet_idx)
        non_empty: list[tuple[int, list[Any]]] = []
        for r_idx in range(ws.nrows):
            row_vals: list[Any] = []
            for c_idx in range(ws.ncols):
                cell = ws.cell(r_idx, c_idx)
                val: Any = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE and isinstance(val, (int, float)):
                    val = xlrd.xldate_as_datetime(val, wb.datemode)
                row_vals.append(val)
            if any(v is not None and str(v).strip() != "" for v in row_vals):
                non_empty.append((r_idx + 1, row_vals))

        if not non_empty:
            continue

        _, header_values = non_empty[0]
        while header_values and (header_values[-1] is None or str(header_values[-1]).strip() == ""):
            header_values.pop()
        if not header_values:
            continue

        headers, _ = _make_unique_headers(header_values)
        width = len(headers)
        raw_rows: list[dict[str, Any]] = []
        for row_num, values in non_empty[1:]:
            padded = list(values) + [None] * max(0, width - len(values))
            record: dict[str, Any] = {"_row_index": row_num}
            for col, cell_val in zip(headers, padded[:width], strict=True):
                record[col] = _clean_cell_value(cell_val)
            raw_rows.append(record)

        sheets.append(ExtractedSheet(sheet_name=ws.name, headers=headers, raw_rows=raw_rows))

    if not sheets:
        raise ValueError("Workbook contains no non-empty sheets.")
    return sheets


def _table_rows_to_sheet(
    *,
    table_name: str,
    raw_columns: list[Any],
    data_rows: list[list[Any]],
    extra_warnings: list[dict[str, Any]] | None = None,
    low_confidence: bool = False,
) -> ExtractedSheet:
    headers, _ = _make_unique_headers(raw_columns)
    width = len(headers)
    raw_rows: list[dict[str, Any]] = []
    for row_idx, values in enumerate(data_rows, start=2):
        padded = list(values) + [None] * max(0, width - len(values))
        record: dict[str, Any] = {"_row_index": row_idx}
        for col, cell_val in zip(headers, padded[:width], strict=True):
            record[col] = _clean_cell_value(cell_val)
        raw_rows.append(record)
    return ExtractedSheet(
        sheet_name=table_name[:100],
        headers=headers,
        raw_rows=raw_rows,
        extra_warnings=extra_warnings or [],
        low_confidence=low_confidence,
    )


def _compact_pdf_table(raw_table: list[list[Any]]) -> tuple[list[Any], list[list[Any]]] | None:
    """Drop all-empty rows and columns; require at least 2 rows (header + data)."""
    non_empty_rows = [
        row for row in raw_table if row and any(c is not None and str(c).strip() != "" for c in row)
    ]
    if len(non_empty_rows) < 2:
        return None
    width = max(len(r) for r in non_empty_rows)
    padded = [list(r) + [None] * (width - len(r)) for r in non_empty_rows]
    kept_cols = [
        idx
        for idx in range(width)
        if any(row[idx] is not None and str(row[idx]).strip() != "" for row in padded)
    ]
    if not kept_cols:
        return None
    compacted = [[row[idx] for idx in kept_cols] for row in padded]
    return compacted[0], compacted[1:]


def parse_pdf_bytes(
    content: bytes,
    filename: str,
    vision_adapter: VisionExtractionAdapter | None = None,
    *,
    max_pdf_pages: int | None = None,
) -> list[ExtractedSheet]:
    """Extract tables deterministically from digital PDFs; fall back to vision OCR if configured."""
    sheets: list[ExtractedSheet] = []
    has_selectable_text = False
    raw_limit = max_pdf_pages if max_pdf_pages is not None else get_settings().max_pdf_pages
    page_limit = max(1, raw_limit)

    with pdfplumber.open(io.BytesIO(content)) as pdf:
        total_pages = len(pdf.pages)
        exceeded_page_limit = total_pages > page_limit
        truncation_warning: dict[str, Any] | None = (
            {
                "row_index": None,
                "column_name": None,
                "description": (
                    f"PDF contains {total_pages} pages, exceeding Settings.max_pdf_pages "
                    f"({page_limit}); extraction processed only the first {page_limit} pages."
                ),
            }
            if exceeded_page_limit
            else None
        )
        pages_to_scan = pdf.pages[:page_limit]

        for page_num, page in enumerate(pages_to_scan, start=1):
            if (page.extract_text() or "").strip():
                has_selectable_text = True

            tables = page.extract_tables() or []
            extracted_on_page = 0
            for t_idx, table in enumerate(tables, start=1):
                compacted = _compact_pdf_table(table)
                if compacted is None:
                    continue
                headers, data_rows = compacted
                sheets.append(
                    _table_rows_to_sheet(
                        table_name=f"Page {page_num} Table {t_idx}",
                        raw_columns=headers,
                        data_rows=data_rows,
                    )
                )
                extracted_on_page += 1

            # Fall back to text-aligned table extraction for borderless digital PDFs
            if extracted_on_page == 0:
                text_tables = (
                    page.extract_tables(
                        {"vertical_strategy": "text", "horizontal_strategy": "text"}
                    )
                    or []
                )
                for t_idx, table in enumerate(text_tables, start=1):
                    compacted = _compact_pdf_table(table)
                    if compacted is None:
                        continue
                    headers, data_rows = compacted
                    if len(headers) < 2:
                        continue
                    sheets.append(
                        _table_rows_to_sheet(
                            table_name=f"Page {page_num} Table {t_idx}",
                            raw_columns=headers,
                            data_rows=data_rows,
                        )
                    )

        if not sheets:
            adapter = vision_adapter or UnconfiguredVisionAdapter()
            if isinstance(adapter, UnconfiguredVisionAdapter):
                if not has_selectable_text:
                    raise VisionProviderNotConfiguredError(
                        "Scanned PDF validated and stored privately, but OCR extraction requires "
                        "GEMINI_API_KEY in backend/.env."
                    )
                raise ValueError(
                    "No structured tables found in PDF. Verify the PDF contains tabular data."
                )
            for page_num, page in enumerate(pages_to_scan, start=1):
                img_buf = io.BytesIO()
                page.to_image(resolution=150).original.save(img_buf, format="PNG")
                vision_out = adapter.extract_tables_from_image(
                    image_bytes=img_buf.getvalue(),
                    mime_type="image/png",
                    source_label=f"{filename} (page {page_num})",
                )
                for proposal in vision_out.tables:
                    warnings = [
                        {
                            "row_index": lc.row_index,
                            "column_name": lc.column_name,
                            "description": f"Low-confidence OCR cell: {lc.reason}",
                        }
                        for lc in proposal.low_confidence_cells
                    ]
                    sheets.append(
                        _table_rows_to_sheet(
                            table_name=f"Page {page_num} {proposal.table_name}",
                            raw_columns=list(proposal.columns),
                            data_rows=proposal.rows,
                            extra_warnings=warnings,
                            low_confidence=proposal.confidence < 0.8 or bool(warnings),
                        )
                    )

        if truncation_warning is not None and sheets:
            sheets[0].extra_warnings.append(truncation_warning)
            sheets[0].low_confidence = True

    if not sheets:
        raise ValueError("No extractable tables found in PDF.")
    return sheets


_IMAGE_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def parse_image_bytes(
    content: bytes,
    filename: str,
    mime_type: str,
    vision_adapter: VisionExtractionAdapter,
) -> list[ExtractedSheet]:
    """Extract tables from images using the configured multimodal vision/OCR adapter."""
    ext = Path(filename).suffix.lower()
    normalized_mime = (
        mime_type
        if mime_type in {"image/png", "image/jpeg", "image/webp"}
        else _IMAGE_MIME_BY_EXT.get(ext, "image/png")
    )
    vision_out = vision_adapter.extract_tables_from_image(
        image_bytes=content,
        mime_type=normalized_mime,
        source_label=filename,
    )
    if not vision_out.tables:
        raise ValueError("No tables detected in the uploaded image.")

    sheets: list[ExtractedSheet] = []
    for proposal in vision_out.tables:
        warnings = [
            {
                "row_index": lc.row_index,
                "column_name": lc.column_name,
                "description": f"Low-confidence OCR cell: {lc.reason}",
            }
            for lc in proposal.low_confidence_cells
        ]
        for msg in proposal.warnings:
            warnings.append({"row_index": None, "column_name": None, "description": msg})
        sheets.append(
            _table_rows_to_sheet(
                table_name=proposal.table_name,
                raw_columns=list(proposal.columns),
                data_rows=proposal.rows,
                extra_warnings=warnings,
                low_confidence=proposal.confidence < 0.85 or bool(warnings),
            )
        )
    return sheets


def parse_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    cleaned = text.replace(",", "").replace("$", "").replace("€", "").replace("%", "")
    try:
        num = float(cleaned)
        return num if math.isfinite(num) else None
    except ValueError:
        return None


def parse_date_with_style(value: Any) -> tuple[str | None, str | None]:
    if value is None or isinstance(value, bool):
        return None, None
    if isinstance(value, datetime):
        return value.date().isoformat(), "iso"
    text = str(value).strip()
    if not text:
        return None, None
    for fmt, style in _DATE_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.date().isoformat(), style
        except ValueError:
            continue
    return None, None


def infer_column_type(column_name: str, values: list[Any]) -> tuple[AllowedFieldType, float, str]:
    non_null = [v for v in values if v is not None]
    if not non_null:
        return "string", 0.5, "Column has no non-empty values; defaulted to string."

    lower_col = column_name.lower()
    total = len(non_null)
    num_count = sum(1 for v in non_null if parse_number(v) is not None)
    date_count = sum(1 for v in non_null if parse_date_with_style(v)[0] is not None)
    bool_count = sum(
        1 for v in non_null if str(v).strip().lower() in {"true", "false", "yes", "no"}
    )
    status_count = sum(1 for v in non_null if str(v).strip().lower() in _STATUS_VALUES)

    if any(k in lower_col for k in ("id", "key", "code")) and num_count < total:
        return "identifier", 0.85, "Identifier keyword detected in column name."
    if date_count / total >= 0.7:
        return "date", round(date_count / total, 2), "Majority of values match date formats."
    if bool_count / total >= 0.8:
        return "boolean", round(bool_count / total, 2), "Majority of values are boolean flags."
    if num_count / total >= 0.7:
        return "number", round(num_count / total, 2), "Majority of values are numeric."
    if "status" in lower_col or "stage" in lower_col or status_count / total >= 0.5:
        return "status", 0.85, "Values or header match workflow status categories."
    return "string", 0.8, "Defaulted to categorical/text string."


def normalize_cell_for_type(value: Any, data_type: str) -> Any:
    if value is None:
        return None
    if data_type == "number":
        parsed = parse_number(value)
        if parsed is None:
            return value
        return int(parsed) if parsed.is_integer() else round(parsed, 4)
    if data_type == "date":
        iso_val, _ = parse_date_with_style(value)
        return iso_val if iso_val is not None else value
    if data_type == "boolean":
        low = str(value).strip().lower()
        if low in {"true", "yes", "1"}:
            return True
        if low in {"false", "no", "0"}:
            return False
        return value
    return str(value).strip()
