import json
import statistics
from typing import Any
from uuid import uuid4

from app.models.entities import QualityIssue
from app.services.extraction import parse_date_with_style, parse_number


def detect_quality_issues(
    *,
    dataset_id: str,
    filename: str,
    sheet_name: str,
    raw_columns: list[str],
    raw_rows: list[dict[str, Any]],
    inferred_types: dict[str, str],
) -> list[QualityIssue]:
    """Run deterministic data-quality checks without mutating raw data."""
    issues: list[QualityIssue] = []

    # 1. Likely header row issue: unnamed columns or mostly empty header names
    unnamed_cols = [c for c in raw_columns if c.startswith("column_")]
    if unnamed_cols:
        issues.append(
            QualityIssue(
                id=str(uuid4()),
                dataset_id=dataset_id,
                issue_type="likely_header_row",
                severity="warning",
                row_index=1,
                column_name=unnamed_cols[0],
                source_location=f"{filename}:{sheet_name}:row 1",
                description=(
                    f"{len(unnamed_cols)} unnamed column header(s) detected "
                    f"({', '.join(unnamed_cols)}). "
                    "Verify whether row 1 is a title banner or rename columns."
                ),
                suggested_action="Rename columns in the schema mapping panel.",
                suggested_value=None,
                resolution="open",
            )
        )

    # 2. Duplicate rows (exact match across all data columns)
    seen_signatures: dict[str, int] = {}
    for row in raw_rows:
        row_idx = int(row.get("_row_index", 0))
        payload = {col: row.get(col) for col in raw_columns}
        sig = json.dumps(payload, sort_keys=True, default=str)
        if sig in seen_signatures:
            first_row = seen_signatures[sig]
            issues.append(
                QualityIssue(
                    id=str(uuid4()),
                    dataset_id=dataset_id,
                    issue_type="duplicate_row",
                    severity="warning",
                    row_index=row_idx,
                    column_name=None,
                    source_location=f"{filename}:{sheet_name}:row {row_idx}",
                    description=f"Row {row_idx} duplicates row {first_row}.",
                    suggested_action=(
                        "Accept to exclude duplicate row from normalized output, "
                        "or dismiss to keep both."
                    ),
                    suggested_value="exclude_row",
                    resolution="open",
                )
            )
        else:
            seen_signatures[sig] = row_idx

    # 3. Column-level checks: missing values, mixed types, inconsistent dates, outliers
    for col in raw_columns:
        col_type = inferred_types.get(col, "string")
        non_null_rows: list[tuple[int, Any]] = []

        for row in raw_rows:
            row_idx = int(row.get("_row_index", 0))
            val = row.get(col)
            if val is None or (isinstance(val, str) and val.strip() == ""):
                issues.append(
                    QualityIssue(
                        id=str(uuid4()),
                        dataset_id=dataset_id,
                        issue_type="missing_value",
                        severity="warning",
                        row_index=row_idx,
                        column_name=col,
                        source_location=f"{filename}:{sheet_name}:row {row_idx}:{col}",
                        description=f"Missing value in '{col}' at row {row_idx}.",
                        suggested_action="Edit cell value if known, or dismiss to leave blank.",
                        suggested_value=None,
                        resolution="open",
                    )
                )
            else:
                non_null_rows.append((row_idx, val))

        if not non_null_rows:
            continue

        if col_type == "number":
            numeric_pairs: list[tuple[int, float]] = []
            for row_idx, val in non_null_rows:
                parsed = parse_number(val)
                if parsed is None:
                    issues.append(
                        QualityIssue(
                            id=str(uuid4()),
                            dataset_id=dataset_id,
                            issue_type="mixed_types",
                            severity="warning",
                            row_index=row_idx,
                            column_name=col,
                            source_location=f"{filename}:{sheet_name}:row {row_idx}:{col}",
                            description=f"Non-numeric value '{val}' in numeric column '{col}'.",
                            suggested_action=(
                                "Correct the cell value or change column type to string."
                            ),
                            suggested_value=None,
                            resolution="open",
                        )
                    )
                else:
                    numeric_pairs.append((row_idx, parsed))

            if len(numeric_pairs) >= 5:
                vals = sorted(v for _, v in numeric_pairs)
                q1 = vals[len(vals) // 4]
                q3 = vals[(3 * len(vals)) // 4]
                iqr = q3 - q1
                if iqr > 0:
                    low_bound = q1 - 3.0 * iqr
                    high_bound = q3 + 3.0 * iqr
                else:
                    stdev = statistics.pstdev(vals)
                    mean = statistics.mean(vals)
                    low_bound = mean - 3.5 * stdev if stdev > 0 else float("-inf")
                    high_bound = mean + 3.5 * stdev if stdev > 0 else float("inf")

                for row_idx, num in numeric_pairs:
                    if num < low_bound or num > high_bound:
                        issues.append(
                            QualityIssue(
                                id=str(uuid4()),
                                dataset_id=dataset_id,
                                issue_type="numeric_outlier",
                                severity="info",
                                row_index=row_idx,
                                column_name=col,
                                source_location=f"{filename}:{sheet_name}:row {row_idx}:{col}",
                                description=f"Potential outlier {num} in '{col}' at row {row_idx}.",
                                suggested_action="Review value; dismiss to keep as valid data.",
                                suggested_value=None,
                                resolution="open",
                            )
                        )

        elif col_type == "date":
            styles_seen: set[str] = set()
            parsed_dates: list[tuple[int, str, str | None]] = []
            for row_idx, val in non_null_rows:
                iso_val, style = parse_date_with_style(val)
                if iso_val is None:
                    issues.append(
                        QualityIssue(
                            id=str(uuid4()),
                            dataset_id=dataset_id,
                            issue_type="mixed_types",
                            severity="warning",
                            row_index=row_idx,
                            column_name=col,
                            source_location=f"{filename}:{sheet_name}:row {row_idx}:{col}",
                            description=f"Unparseable date '{val}' in '{col}' at row {row_idx}.",
                            suggested_action="Edit cell to YYYY-MM-DD or change column type.",
                            suggested_value=None,
                            resolution="open",
                        )
                    )
                else:
                    if style:
                        styles_seen.add(style)
                    parsed_dates.append((row_idx, iso_val, style))

            if len(styles_seen) > 1:
                for row_idx, iso_val, style in parsed_dates:
                    if style != "iso":
                        issues.append(
                            QualityIssue(
                                id=str(uuid4()),
                                dataset_id=dataset_id,
                                issue_type="inconsistent_date",
                                severity="warning",
                                row_index=row_idx,
                                column_name=col,
                                source_location=f"{filename}:{sheet_name}:row {row_idx}:{col}",
                                description=f"Non-ISO date format at row {row_idx} in '{col}'.",
                                suggested_action=f"Accept to standardize to {iso_val}.",
                                suggested_value=iso_val,
                                resolution="open",
                            )
                        )

    return issues
