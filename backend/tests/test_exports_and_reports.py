import io

import openpyxl
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_aligned_excel_export_sheets_values_and_pdf_report(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="export-alice@example.com")
    bob = register_and_get_headers(client, email="export-bob@example.com")

    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Operations Q4"}).json()[
        "id"
    ]

    csv_bytes = (
        b"Team,Status,Hours,Report_Date\n"
        b"Core:Infra/Ops,Done,12,2026-11-01\n"
        b"Core:Infra/Ops,Done,12,2026-11-01\n"  # duplicate
        b"Platform_Very_Long_Team_Name_Exceeding_Thirty_One_Chars,Blocked,8,2026-11-02\n"
    )
    client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[("files", ("ops.csv", csv_bytes, "text/csv"))],
    )

    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    ds_id = datasets[0]["id"]
    detail = client.get(f"/api/v1/datasets/{ds_id}", headers=alice).json()
    dup = next(q for q in detail["quality_issues"] if q["issue_type"] == "duplicate_row")

    client.patch(
        f"/api/v1/datasets/{ds_id}/mappings",
        headers=alice,
        json={
            "issue_resolutions": [{"issue_id": dup["id"], "resolution": "accepted"}],
            "confirm_mappings": True,
        },
    )

    # Preview Excel export
    preview = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx/preview",
        headers=alice,
        json={"dataset_ids": [ds_id], "segment_by": "team"},
    )
    assert preview.status_code == 200, preview.text
    p_data = preview.json()
    assert p_data["total_active_rows"] == 2
    assert p_data["excluded_rows"] == 1
    sheet_names_preview = [s["sheet_name"] for s in p_data["sheets"]]
    assert "Master" in sheet_names_preview
    assert "Data Dictionary" in sheet_names_preview
    assert "Processing Notes" in sheet_names_preview

    # Generate Excel workbook and inspect sheets + values with OpenPyXL
    export_resp = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx",
        headers=alice,
        json={"dataset_ids": [ds_id], "segment_by": "team"},
    )
    assert export_resp.status_code == 201, export_resp.text
    export_info = export_resp.json()

    dl_xlsx = client.get(export_info["download_url"])
    assert dl_xlsx.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(dl_xlsx.content))
    assert "Master" in wb.sheetnames
    assert "Data Dictionary" in wb.sheetnames
    assert "Processing Notes" in wb.sheetnames
    assert all(len(name) <= 31 for name in wb.sheetnames)

    master_ws = wb["Master"]
    # 1 header + 2 active rows (excluded duplicate omitted from Master)
    assert master_ws.max_row == 3

    notes_text = "\n".join(
        " ".join(str(c) for c in row if c is not None)
        for row in wb["Processing Notes"].iter_rows(values_only=True)
    )
    assert "Excluded rows omitted from Master: 1" in notes_text
    wb.close()

    # Generate dashboard then PDF report
    dash_resp = client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=alice,
        json={"dataset_id": ds_id},
    )
    assert dash_resp.status_code == 201

    pdf_resp = client.post(
        f"/api/v1/projects/{proj_id}/reports/pdf",
        headers=alice,
        json={
            "reporting_period": "Nov 2026",
            "sections": ["overview", "kpis", "charts", "data_notes"],
        },
    )
    assert pdf_resp.status_code == 201, pdf_resp.text
    dl_pdf = client.get(pdf_resp.json()["download_url"])
    assert dl_pdf.status_code == 200
    assert dl_pdf.content.startswith(b"%PDF-")

    # Cross-user access blocked
    assert client.get(f"/api/v1/projects/{proj_id}/exports", headers=bob).status_code == 403
    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/exports/xlsx",
            headers=bob,
            json={"dataset_ids": [ds_id]},
        ).status_code
        == 403
    )


def test_incompatible_schemas_blocked_from_merging(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="merge-block@example.com")
    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Schemas"}).json()["id"]

    client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            ("files", ("a.csv", b"col_a,col_b\n1,2\n", "text/csv")),
            ("files", ("b.csv", b"col_x,col_y\n3,4\n", "text/csv")),
        ],
    )
    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    ids = [d["id"] for d in datasets]

    resp = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx",
        headers=alice,
        json={"dataset_ids": ids},
    )
    assert resp.status_code == 400
    assert "Incompatible schemas" in resp.json()["detail"]
