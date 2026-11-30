import io
from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pdfplumber
import pytest
import redis
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image
from pydantic import ValidationError
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_storage
from app.core.config import DEV_DEFAULT_SECRET_KEY, Settings, get_settings
from app.infra.db import create_db_engine, get_db, init_db
from app.infra.queue import RedisJobQueueAdapter
from app.infra.storage import LocalPrivateStorageAdapter
from app.infra.vision import ExtractedTableProposal, VisionExtractionOutput
from app.main import create_app
from app.models.entities import JobRecord
from app.services.extraction import parse_pdf_bytes
from app.worker import recover_undispatched_jobs
from tests.conftest import register_and_get_headers


class _FakeVisionAdapter:
    provider_name = "fake-vision"
    model_version = "v1"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def extract_tables_from_image(
        self, *, image_bytes: bytes, mime_type: str, source_label: str
    ) -> VisionExtractionOutput:
        del image_bytes, mime_type
        self.calls.append(source_label)
        return VisionExtractionOutput(
            tables=[
                ExtractedTableProposal(
                    table_name="OCR Table",
                    columns=["Item", "Qty"],
                    rows=[[source_label, 1]],
                    confidence=0.92,
                )
            ]
        )


def _make_multipage_scanned_pdf(pages: int) -> bytes:
    img = Image.new("RGB", (80, 60), color=(255, 255, 255))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")

    pdf = FPDF()
    for _ in range(pages):
        img_buf.seek(0)
        pdf.add_page()
        pdf.image(img_buf, x=10, y=10, w=50)
    return bytes(pdf.output())


def test_pdf_ocr_uses_configured_max_pages_and_warns_when_exceeded() -> None:
    pdf_bytes = _make_multipage_scanned_pdf(7)

    # All 7 pages processed when max_pdf_pages >= 7 (previously silently stopped at 5)
    adapter_full = _FakeVisionAdapter()
    sheets_full = parse_pdf_bytes(
        pdf_bytes, "scan7.pdf", vision_adapter=adapter_full, max_pdf_pages=10
    )
    assert len(adapter_full.calls) == 7
    assert len(sheets_full) == 7
    assert all(not s.extra_warnings for s in sheets_full)

    # Respects lower Settings.max_pdf_pages limit and records truncation warning
    adapter_capped = _FakeVisionAdapter()
    sheets_capped = parse_pdf_bytes(
        pdf_bytes, "scan7.pdf", vision_adapter=adapter_capped, max_pdf_pages=6
    )
    assert len(adapter_capped.calls) == 6
    assert len(sheets_capped) == 6
    assert sheets_capped[0].low_confidence is True
    assert any(
        "exceeding Settings.max_pdf_pages (6)" in w["description"]
        for w in sheets_capped[0].extra_warnings
    )


def test_empty_upload_lists_all_eight_supported_formats(client: TestClient) -> None:
    headers = register_and_get_headers(client, email="empty-up@example.com")
    proj_id = client.post("/api/v1/projects", headers=headers, json={"name": "Empty Check"}).json()[
        "id"
    ]

    resp = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=headers,
        files=[],
    )
    assert resp.status_code == 422
    detail = resp.json()["detail"].upper()
    for fmt in ("CSV", "XLSX", "XLS", "PDF", "PNG", "JPG", "JPEG", "WEBP"):
        assert fmt in detail


def test_redis_dispatch_failure_recovers_via_outbox_sweep(tmp_path: Path) -> None:
    db_file = tmp_path / "outbox.db"
    storage_dir = tmp_path / "outbox_storage"
    settings = Settings(
        app_env="test",
        secret_key="outbox-test-secret",
        database_url=f"sqlite:///{db_file.as_posix()}",
        storage_dir=str(storage_dir),
        job_queue_backend="redis",
        redis_url="redis://localhost:6379/0",
        redis_queue_key="aad:test_outbox_unused",
    )
    engine = create_db_engine(settings)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    init_db(engine)
    storage = LocalPrivateStorageAdapter(settings.resolved_storage_dir)

    app = create_app(settings)

    def override_get_db() -> Generator[Session]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_storage] = lambda: storage

    with TestClient(app) as client:
        headers = register_and_get_headers(client, email="outbox@example.com")
        proj_id = client.post("/api/v1/projects", headers=headers, json={"name": "Outbox"}).json()[
            "id"
        ]

        with patch.object(
            redis.Redis,
            "rpush",
            side_effect=redis.ConnectionError("Simulated Redis outage"),
        ):
            up = client.post(
                f"/api/v1/projects/{proj_id}/files",
                headers=headers,
                files=[("files", ("orders.csv", b"Order,Amount\nO1,42\n", "text/csv"))],
            )
        assert up.status_code == 201, up.text
        item = up.json()["results"][0]
        assert item["accepted"] is True
        file_id = item["file"]["id"]
        job_id = item["job_id"]

        with TestingSessionLocal() as db:
            job_row = db.get(JobRecord, job_id)
            assert job_row is not None
            assert job_row.status == "queued"
            assert job_row.dispatched_at is None

        # Outbox sweep recovers undispatched job cleanly even without Redis RPUSH
        recovered = recover_undispatched_jobs(
            TestingSessionLocal, storage, stale_after_seconds=0
        )
        assert recovered == 1

        job_after = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
        assert job_after["status"] == "completed"
        file_after = client.get(f"/api/v1/files/{file_id}", headers=headers).json()
        assert file_after["status"] == "completed"

        # Verify adapter outbox retry when dispatched_at is None and Redis is reachable
        adapter = RedisJobQueueAdapter(settings.redis_url, settings.redis_queue_key)
        adapter.client.delete(settings.redis_queue_key)
        with patch.object(
            redis.Redis,
            "rpush",
            side_effect=redis.ConnectionError("Transient outage"),
        ):
            reprocess_resp = client.post(f"/api/v1/files/{file_id}/reprocess", headers=headers)
        assert reprocess_resp.status_code == 200
        assert client.get(f"/api/v1/files/{file_id}", headers=headers).json()["status"] == "queued"

        with TestingSessionLocal() as db:
            adapter.dispatch_committed(db)
        assert adapter.client.llen(settings.redis_queue_key) >= 1
        adapter.client.delete(settings.redis_queue_key)


def test_dashboard_context_normalization_multi_dataset_and_stacked_bar(
    client: TestClient,
) -> None:
    headers = register_and_get_headers(client, email="dash-bugs@example.com")

    # Accepts domain alias on project creation and normalizes to ReportingContext
    p_resp = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Sales Context", "reporting_context": "sales"},
    )
    assert p_resp.status_code == 201
    proj_id = p_resp.json()["id"]

    p_alias = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "PM Alias", "reporting_context": "software_pm"},
    )
    assert p_alias.status_code == 201
    assert p_alias.json()["reporting_context"] == "project_management"

    # Upload 2 datasets with generic col names so reporting_context is tested directly
    client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=headers,
        files=[
            (
                "files",
                ("part1.csv", b"Owner,Status,Value\nAlice,Done,10\nBob,Todo,5\n", "text/csv"),
            ),
            (
                "files",
                ("part2.csv", b"Owner,Status,Value\nAlice,Todo,15\nCarol,Done,20\n", "text/csv"),
            ),
        ],
    )

    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=headers).json()
    assert len(datasets) == 2
    assert len(datasets[0]["mappings"]) == 3  # Included on DatasetSummaryOut (#14)

    # Generate dashboard without dataset_id or domain_override:
    # - Uses project.reporting_context ('sales') as default (#7)
    # - Collects all eligible datasets (#8)
    gen = client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=headers,
        json={},
    )
    assert gen.status_code == 201, gen.text
    dash = gen.json()
    assert dash["domain"] == "sales"
    assert len(dash["dataset_ids"]) == 2
    assert dash["active_row_count"] == 4

    # Normalizes 'project_management' alias on dashboard override (#7)
    gen_alias = client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=headers,
        json={"domain_override": "project_management"},
    )
    assert gen_alias.status_code == 201
    dash_pm = gen_alias.json()
    assert dash_pm["domain"] == "software_pm"

    # Switch first bar chart to stacked_bar and inspect multi-series breakdown (#11)
    bar_chart = next(c for c in dash_pm["charts"] if c["chart_type"] == "bar")
    patched = client.patch(
        f"/api/v1/dashboards/{dash_pm['id']}",
        headers=headers,
        json={"widgets": [{"id": bar_chart["id"], "chart_type": "stacked_bar"}]},
    )
    assert patched.status_code == 200, patched.text
    stacked = next(c for c in patched.json()["charts"] if c["id"] == bar_chart["id"])
    assert stacked["chart_type"] == "stacked_bar"
    assert set(stacked["series_keys"]) == {"Done", "Todo"}
    alice_pt = next(pt for pt in stacked["series"] if pt["label"] == "Alice")
    assert alice_pt["breakdown"]["Done"] == 10
    assert alice_pt["breakdown"]["Todo"] == 15
    assert alice_pt["value"] == 25


def test_multi_dataset_excel_type_checks_data_dictionary_and_pdf_table_rows(
    client: TestClient,
) -> None:
    headers = register_and_get_headers(client, email="exports-sec-c@example.com")
    proj_resp = client.post(
        "/api/v1/projects", headers=headers, json={"name": "Multi Export"}
    )
    proj_id = proj_resp.json()["id"]

    client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=headers,
        files=[
            ("files", ("a.csv", b"Owner,Status,Amount\nAlice,Done,100\n", "text/csv")),
            ("files", ("b.csv", b"Owner,Status,Amount\nBob,Todo,200\n", "text/csv")),
            ("files", ("c.csv", b"Owner,Status,Amount\nCarol,Pending,2026-11-01\n", "text/csv")),
        ],
    )
    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=headers).json()
    by_name = {d["source_filename"]: d for d in datasets}
    id_a = by_name["a.csv"]["id"]
    id_b = by_name["b.csv"]["id"]
    id_c = by_name["c.csv"]["id"]

    # Force a text subtype difference between a.csv (status) and b.csv (string)
    b_status_map = next(m for m in by_name["b.csv"]["mappings"] if m["canonical_field"] == "status")
    client.patch(
        f"/api/v1/datasets/{id_b}/mappings",
        headers=headers,
        json={"mappings": [{"mapping_id": b_status_map["id"], "data_type": "string"}]},
    )

    # Incompatible date vs number on 'amount' in c.csv is rejected (#15)
    bad_export = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx",
        headers=headers,
        json={"dataset_ids": [id_a, id_c]},
    )
    assert bad_export.status_code == 400
    assert "data type" in bad_export.json()["detail"].lower()

    # Text widening succeeds with warning; Data Dictionary includes all datasets (#15, #16)
    preview = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx/preview",
        headers=headers,
        json={"dataset_ids": [id_a, id_b]},
    )
    assert preview.status_code == 200
    p_json = preview.json()
    assert any("mixes text subtypes" in w for w in p_json["warnings"])
    dict_sheet_preview = next(s for s in p_json["sheets"] if s["sheet_name"] == "Data Dictionary")
    assert dict_sheet_preview["row_count"] == 6

    xlsx_resp = client.post(
        f"/api/v1/projects/{proj_id}/exports/xlsx",
        headers=headers,
        json={"dataset_ids": [id_a, id_b]},
    )
    assert xlsx_resp.status_code == 201
    wb = openpyxl.load_workbook(io.BytesIO(client.get(xlsx_resp.json()["download_url"]).content))
    dict_rows = list(wb["Data Dictionary"].iter_rows(values_only=True))
    wb.close()
    assert len(dict_rows) == 7  # 1 header + 3 mappings from a.csv + 3 mappings from b.csv
    dataset_col_values = {row[0] for row in dict_rows[1:]}
    assert dataset_col_values == {"a.csv", "b.csv"}

    # Generate dashboard and PDF report; assert table widget rows render inside PDF (#17)
    client.post(
        f"/api/v1/projects/{proj_id}/dashboard/generate",
        headers=headers,
        json={"dataset_id": id_a},
    )
    pdf_resp = client.post(
        f"/api/v1/projects/{proj_id}/reports/pdf",
        headers=headers,
        json={
            "reporting_period": "Nov 2026",
            "sections": ["overview", "kpis", "charts", "data_notes"],
        },
    )
    assert pdf_resp.status_code == 201
    pdf_bytes = client.get(pdf_resp.json()["download_url"]).content
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        extracted_pdf_text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert "Alice" in extracted_pdf_text
    assert "100" in extracted_pdf_text


def test_production_config_guards_reject_insecure_defaults() -> None:
    # Development/test allow defaults
    dev_settings = Settings(_env_file=None, app_env="development")
    assert dev_settings.is_production is False

    # Production rejects default/placeholder/short secret_key
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, app_env="production", cookie_secure=True)

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key=DEV_DEFAULT_SECRET_KEY,
            cookie_secure=True,
        )

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, app_env="production", secret_key="too-short", cookie_secure=True)

    # Production rejects cookie_secure=False
    strong_secret = "prod-secret-value-at-least-32-chars-long"
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            _env_file=None,
            app_env="production",
            secret_key=strong_secret,
            cookie_secure=False,
        )

    # Valid production config succeeds
    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        secret_key=strong_secret,
        cookie_secure=True,
    )
    assert prod_settings.is_production is True
    assert prod_settings.cookie_secure is True
