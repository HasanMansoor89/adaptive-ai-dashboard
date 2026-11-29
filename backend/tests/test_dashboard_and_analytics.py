from fastapi.testclient import TestClient

from tests.conftest import register_and_get_headers


def test_dashboard_generation_deterministic_kpis_filters_and_edits(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="dash-alice@example.com")
    bob = register_and_get_headers(client, email="dash-bob@example.com")

    proj_id = client.post(
        "/api/v1/projects", headers=alice, json={"name": "Sprint Metrics"}
    ).json()["id"]

    csv_data = (
        b"Sprint,Story,Status,Points,Due_Date\n"
        b"S1,Auth,Done,5,2026-11-01\n"
        b"S1,Upload,Done,3,2026-11-02\n"
        b"S1,Upload,Done,3,2026-11-02\n"  # duplicate
        b"S2,Charts,In Progress,8,2026-11-10\n"
        b"S2,Export,Todo,4,2026-11-12\n"
    )
    up = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[("files", ("sprint.csv", csv_data, "text/csv"))],
    )
    assert up.status_code == 201

    ds_list = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    ds_id = ds_list[0]["id"]
    detail = client.get(f"/api/v1/datasets/{ds_id}", headers=alice).json()
    dup_issue = next(q for q in detail["quality_issues"] if q["issue_type"] == "duplicate_row")

    # Accept duplicate exclusion and confirm mappings
    client.patch(
        f"/api/v1/datasets/{ds_id}/mappings",
        headers=alice,
        json={
            "issue_resolutions": [{"issue_id": dup_issue["id"], "resolution": "accepted"}],
            "confirm_mappings": True,
        },
    )

    gen = client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=alice,
        json={"dataset_id": ds_id},
    )
    assert gen.status_code == 201, gen.text
    dash = gen.json()

    assert dash["domain"] == "software_pm"
    assert dash["mappings_confirmed"] is True
    assert dash["active_row_count"] == 4  # 5 raw minus 1 excluded duplicate
    assert dash["ai_provider"] == "deterministic"

    kpis = {k["name"]: k for k in dash["kpis"]}
    assert kpis["Total Records"]["value"] == 4
    assert kpis["Total points"]["value"] == 20
    assert kpis["Average points"]["value"] == 5

    chart_types = {c["chart_type"] for c in dash["charts"]}
    assert "burndown" in chart_types
    assert "bar" in chart_types

    # Filter by status=Done -> should sum only 5 + 3 = 8 across 2 rows
    filtered = client.post(
        f"/api/v1/dashboards/{dash['id']}/query",
        headers=alice,
        json={"dimension_filters": {"status": "Done"}},
    )
    assert filtered.status_code == 200
    f_data = filtered.json()
    assert f_data["active_row_count"] == 2
    f_kpis = {k["name"]: k for k in f_data["kpis"]}
    assert f_kpis["Total Records"]["value"] == 2
    assert f_kpis["Total points"]["value"] == 8

    # Filter by date range (2026-11-10 to 2026-11-12) -> 8 + 4 = 12
    date_filtered = client.post(
        f"/api/v1/dashboards/{dash['id']}/query",
        headers=alice,
        json={"date_field": "due_date", "date_from": "2026-11-10", "date_to": "2026-11-12"},
    )
    assert date_filtered.status_code == 200
    assert date_filtered.json()["active_row_count"] == 2
    d_kpis = {k["name"]: k for k in date_filtered.json()["kpis"]}
    assert d_kpis["Total points"]["value"] == 12

    # Edit dashboard: switch first chart type and remove table widget
    first_chart = dash["charts"][0]
    table_chart = next(c for c in dash["charts"] if c["chart_type"] == "table")
    edited = client.patch(
        f"/api/v1/dashboards/{dash['id']}",
        headers=alice,
        json={
            "title": "Executive Sprint Overview",
            "widgets": [{"id": first_chart["id"], "chart_type": "pie"}],
            "remove_widget_ids": [table_chart["id"]],
        },
    )
    assert edited.status_code == 200
    ed_data = edited.json()
    assert ed_data["title"] == "Executive Sprint Overview"
    assert ed_data["version"] == 2
    assert all(c["id"] != table_chart["id"] for c in ed_data["charts"])
    assert next(c for c in ed_data["charts"] if c["id"] == first_chart["id"])["chart_type"] == "pie"

    # Cross-user access blocked
    assert client.get(f"/api/v1/projects/{proj_id}/dashboard", headers=bob).status_code == 403
    assert (
        client.post(f"/api/v1/dashboards/{dash['id']}/query", headers=bob, json={}).status_code
        == 403
    )


def test_domain_inference_sales_and_generic_fallback(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="domains@example.com")

    p_sales = client.post("/api/v1/projects", headers=alice, json={"name": "Sales"}).json()["id"]
    sales_csv = b"Customer,Deal,Revenue,Stage\nAcme,Enterprise,12000,Won\nBeta,Starter,3000,Open\n"
    client.post(
        f"/api/v1/projects/{p_sales}/files",
        headers=alice,
        files=[("files", ("sales.csv", sales_csv, "text/csv"))],
    )
    sales_dash = client.post(
        f"/api/v1/projects/{p_sales}/dashboard/generate",
        headers=alice,
        json={},
    ).json()
    assert sales_dash["domain"] == "sales"

    p_gen = client.post("/api/v1/projects", headers=alice, json={"name": "Misc"}).json()["id"]
    gen_csv = b"Alpha,Beta,Gamma\nOne,10,Red\nTwo,20,Blue\n"
    client.post(
        f"/api/v1/projects/{p_gen}/files",
        headers=alice,
        files=[("files", ("misc.csv", gen_csv, "text/csv"))],
    )
    gen_dash = client.post(
        f"/api/v1/projects/{p_gen}/dashboard/generate",
        headers=alice,
        json={},
    ).json()
    assert gen_dash["domain"] == "generic"
