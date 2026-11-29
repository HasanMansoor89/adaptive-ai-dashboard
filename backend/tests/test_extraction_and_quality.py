import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from tests.conftest import register_and_get_headers


def _make_multisheet_xlsx() -> bytes:
    wb = Workbook()
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "Tasks"
    ws1.append(["Task", "Status", "Points", "Due_Date"])
    ws1.append(["API Auth", "Done", 5, "2026-11-01"])
    ws1.append(["Upload Grid", "In Progress", 8, "11/15/2026"])
    ws1.append(["API Auth", "Done", 5, "2026-11-01"])  # duplicate row
    ws1.append(["Outlier Spike", "Done", 999, "2026-11-20"])
    ws1.append(["Normal Task", "Done", 3, "2026-11-21"])
    ws1.append(["Extra Task", "Todo", 2, "2026-11-22"])
    ws1.append(["Mixed Row", "Done", "abc", None])  # mixed type + missing date

    ws2 = wb.create_sheet("Summary")
    ws2.append(["Team", "Velocity"])
    ws2.append(["Core", 21])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_multisheet_extraction_quality_flags_and_raw_immutability(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="phase1@example.com")
    bob = register_and_get_headers(client, email="phase1-other@example.com")

    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Phase 1"}).json()["id"]
    xlsx_bytes = _make_multisheet_xlsx()

    upload = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            (
                "files",
                (
                    "sprint_data.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            )
        ],
    )
    assert upload.status_code == 201
    file_info = upload.json()["results"][0]["file"]
    assert file_info["status"] == "needs_review"

    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    assert len(datasets) == 2
    assert {d["sheet_name"] for d in datasets} == {"Tasks", "Summary"}

    tasks_ds = next(d for d in datasets if d["sheet_name"] == "Tasks")
    detail = client.get(f"/api/v1/datasets/{tasks_ds['id']}", headers=alice).json()
    assert detail["row_count"] == 7

    # Authorization boundary on dataset endpoints
    assert client.get(f"/api/v1/datasets/{tasks_ds['id']}", headers=bob).status_code == 403

    issue_types = {q["issue_type"] for q in detail["quality_issues"]}
    assert "duplicate_row" in issue_types
    assert "inconsistent_date" in issue_types
    assert "missing_value" in issue_types
    assert "mixed_types" in issue_types
    assert "numeric_outlier" in issue_types

    # Accept duplicate exclusion & inconsistent date fix, rename column, edit cell, confirm
    dup_issue = next(q for q in detail["quality_issues"] if q["issue_type"] == "duplicate_row")
    date_issue = next(q for q in detail["quality_issues"] if q["issue_type"] == "inconsistent_date")
    points_mapping = next(m for m in detail["mappings"] if m["source_field"] == "Points")

    patch_resp = client.patch(
        f"/api/v1/datasets/{tasks_ds['id']}/mappings",
        headers=alice,
        json={
            "mappings": [{"mapping_id": points_mapping["id"], "canonical_field": "story_points"}],
            "cell_overrides": [{"row_index": 8, "column_key": "story_points", "value": 4}],
            "issue_resolutions": [
                {"issue_id": dup_issue["id"], "resolution": "accepted"},
                {"issue_id": date_issue["id"], "resolution": "accepted"},
            ],
            "confirm_mappings": True,
        },
    )
    assert patch_resp.status_code == 200, patch_resp.text
    updated = patch_resp.json()

    assert updated["mappings_confirmed"] is True
    assert len(updated["transformations"]) >= 4

    # Raw rows remained completely untouched
    raw_row_8 = next(r for r in updated["raw_rows"] if r["_row_index"] == 8)
    assert raw_row_8["Points"] == "abc"
    raw_row_3 = next(r for r in updated["raw_rows"] if r["_row_index"] == 3)
    assert raw_row_3["Due_Date"] == "11/15/2026"

    # Normalized rows reflect overrides and exclusions without deleting raw rows
    norm_row_8 = next(r for r in updated["normalized_rows"] if r["_row_index"] == 8)
    assert norm_row_8["story_points"] == 4
    norm_row_3 = next(r for r in updated["normalized_rows"] if r["_row_index"] == 3)
    assert norm_row_3["due_date"] == "2026-11-15"
    norm_dup = next(
        r for r in updated["normalized_rows"] if r["_row_index"] == dup_issue["row_index"]
    )
    assert norm_dup["_excluded"] is True
