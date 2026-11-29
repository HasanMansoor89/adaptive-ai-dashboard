import io

import openpyxl
from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_full_mvp_pipeline_upload_to_review_dashboard_excel_and_pdf(client: TestClient) -> None:
    headers = register_and_get_headers(client, email="e2e-pm@example.com", full_name="E2E PM")

    # Phase 0: Project + File upload
    proj = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "E2E Delivery", "reporting_context": "project_management"},
    ).json()
    project_id = proj["id"]

    csv_payload = (
        b"Sprint,Story,Status,Points,Target_Date\n"
        b"S1,Login,Done,5,2026-11-01\n"
        b"S1,Upload,Done,3,11/02/2026\n"
        b"S2,Charts,In Progress,8,2026-11-10\n"
        b"S2,Charts,In Progress,8,2026-11-10\n"
    )
    up = client.post(
        f"/api/v1/projects/{project_id}/files",
        headers=headers,
        files=[("files", ("delivery.csv", csv_payload, "text/csv"))],
    )
    assert up.status_code == 201
    assert up.json()["results"][0]["accepted"] is True

    # Phase 1: Review + fix inconsistent date + exclude duplicate + confirm mappings
    ds = client.get(f"/api/v1/projects/{project_id}/datasets", headers=headers).json()[0]
    detail = client.get(f"/api/v1/datasets/{ds['id']}", headers=headers).json()

    dup_id = next(q["id"] for q in detail["quality_issues"] if q["issue_type"] == "duplicate_row")
    date_id = next(
        q["id"] for q in detail["quality_issues"] if q["issue_type"] == "inconsistent_date"
    )
    reviewed = client.patch(
        f"/api/v1/datasets/{ds['id']}/mappings",
        headers=headers,
        json={
            "issue_resolutions": [
                {"issue_id": dup_id, "resolution": "accepted"},
                {"issue_id": date_id, "resolution": "accepted"},
            ],
            "confirm_mappings": True,
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["mappings_confirmed"] is True

    # Phase 2: Generate dashboard + apply filter
    dash = client.post(
        f"/api/v1/projects/{project_id}/dashboard/generate",
        headers=headers,
        json={"dataset_id": ds["id"]},
    ).json()
    assert dash["domain"] == "software_pm"
    assert dash["active_row_count"] == 3
    kpis = {k["name"]: k["value"] for k in dash["kpis"]}
    assert kpis["Total points"] == 16

    filtered = client.post(
        f"/api/v1/dashboards/{dash['id']}/query",
        headers=headers,
        json={"dimension_filters": {"status": "Done"}},
    ).json()
    assert filtered["active_row_count"] == 2
    assert {k["name"]: k["value"] for k in filtered["kpis"]}["Total points"] == 8

    # Phase 3: Excel export + PDF report
    xlsx_meta = client.post(
        f"/api/v1/projects/{project_id}/exports/xlsx",
        headers=headers,
        json={"dataset_ids": [ds["id"]], "segment_by": "sprint"},
    ).json()
    xlsx_bytes = client.get(xlsx_meta["download_url"]).content
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert set(wb.sheetnames) >= {"Master", "S1", "S2", "Data Dictionary", "Processing Notes"}
    assert wb["Master"].max_row == 4  # header + 3 active rows
    wb.close()

    pdf_meta = client.post(
        f"/api/v1/projects/{project_id}/reports/pdf",
        headers=headers,
        json={"reporting_period": "Nov 2026"},
    ).json()
    pdf_bytes = client.get(pdf_meta["download_url"]).content
    assert pdf_bytes.startswith(b"%PDF-")
