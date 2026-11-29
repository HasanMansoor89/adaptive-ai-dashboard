import io

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.core.config import Settings
from tests.conftest import register_and_get_headers


def _make_xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "SprintTasks"
    ws.append(["Task", "Status", "Points"])
    ws.append(["Setup API", "Done", 5])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_valid_csv_and_xlsx_upload_signed_download_and_authz(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="alice@example.com")
    bob = register_and_get_headers(client, email="bob@example.com")

    proj = client.post("/api/v1/projects", headers=alice, json={"name": "Ingestion Test"})
    project_id = proj.json()["id"]

    csv_bytes = b"task,status,points\nAuth,Done,3\nUpload,In Progress,5\n"
    xlsx_bytes = _make_xlsx_bytes()

    upload_resp = client.post(
        f"/api/v1/projects/{project_id}/files",
        headers=alice,
        files=[
            ("files", ("tasks.csv", csv_bytes, "text/csv")),
            (
                "files",
                (
                    "sprint.xlsx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            ),
        ],
    )
    assert upload_resp.status_code == 201, upload_resp.text
    results = upload_resp.json()["results"]
    assert len(results) == 2
    assert all(item["accepted"] for item in results)

    csv_file = results[0]["file"]
    job_id = results[0]["job_id"]
    assert csv_file["status"] == "completed"

    # Job status reachable by owner, forbidden for other user
    assert client.get(f"/api/v1/jobs/{job_id}", headers=alice).json()["status"] == "completed"
    assert client.get(f"/api/v1/jobs/{job_id}", headers=bob).status_code == 403

    # Other user cannot list, inspect, or upload into Alice's project
    assert client.get(f"/api/v1/projects/{project_id}/files", headers=bob).status_code == 403
    assert client.get(f"/api/v1/files/{csv_file['id']}", headers=bob).status_code == 403

    # Signed download URL serves original bytes; tampered token is rejected
    dl_ok = client.get(csv_file["download_url"])
    assert dl_ok.status_code == 200
    assert dl_ok.content == csv_bytes

    tampered = client.get(f"/api/v1/files/{csv_file['id']}/download?token=invalid.tamperedtoken")
    assert tampered.status_code == 403


def test_malicious_and_invalid_files_fail_without_blocking_valid_files(
    client: TestClient, test_settings: Settings
) -> None:
    alice = register_and_get_headers(client, email="alice2@example.com")
    project_id = client.post("/api/v1/projects", headers=alice, json={"name": "Safety"}).json()[
        "id"
    ]

    valid_csv = b"id,value\n1,100\n"
    empty_csv = b""
    bad_ext = (b"MZ\x90\x00", "malware.exe", "application/x-msdownload")
    spoofed_xlsx = (
        b"not a zip file",
        "corrupt.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    encrypted_xlsx = (
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64,
        "locked.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    binary_csv = (b"col1,col2\x00\x01\x02", "binary.csv", "text/csv")
    oversized_csv = (
        b"a,b\n" + b"1,2\n" * (test_settings.max_upload_bytes // 3),
        "huge.csv",
        "text/csv",
    )

    resp = client.post(
        f"/api/v1/projects/{project_id}/files",
        headers=alice,
        files=[
            ("files", ("clean.csv", valid_csv, "text/csv")),
            ("files", ("empty.csv", empty_csv, "text/csv")),
            ("files", (bad_ext[1], bad_ext[0], bad_ext[2])),
            ("files", (spoofed_xlsx[1], spoofed_xlsx[0], spoofed_xlsx[2])),
            ("files", (encrypted_xlsx[1], encrypted_xlsx[0], encrypted_xlsx[2])),
            ("files", (binary_csv[1], binary_csv[0], binary_csv[2])),
            ("files", (oversized_csv[1], oversized_csv[0], oversized_csv[2])),
        ],
    )
    assert resp.status_code == 201
    results = {r["original_filename"]: r for r in resp.json()["results"]}

    assert results["clean.csv"]["accepted"] is True
    assert results["empty.csv"]["accepted"] is False
    assert results["malware.exe"]["accepted"] is False
    assert results["corrupt.xlsx"]["accepted"] is False
    assert results["locked.xlsx"]["accepted"] is False
    assert "Encrypted" in results["locked.xlsx"]["error"]
    assert results["binary.csv"]["accepted"] is False
    assert results["huge.csv"]["accepted"] is False

    stored = client.get(f"/api/v1/projects/{project_id}/files", headers=alice).json()
    assert len(stored) == 1
    assert stored[0]["original_filename"] == "clean.csv"
