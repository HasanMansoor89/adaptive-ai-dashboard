import io
import json
from datetime import date

import httpx
import openpyxl
import xlwt
from fastapi.testclient import TestClient
from fpdf import FPDF
from PIL import Image

from app.infra.vision import GeminiVisionExtractionAdapter
from app.services.extraction import parse_image_bytes, parse_pdf_bytes
from tests.conftest import register_and_get_headers


def _make_table_pdf_bytes(*, bordered: bool = True) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    rows = [
        ["Sprint", "Story", "Status", "Points"],
        ["S1", "PDF Parser", "Done", "5"],
        ["S1", "Image OCR", "Todo", "3"],
    ]
    col_w = 42
    row_h = 8
    border = 1 if bordered else 0
    for row in rows:
        for cell in row:
            pdf.cell(col_w, row_h, cell, border=border)
        pdf.ln(row_h)
    return bytes(pdf.output())


def _make_scanned_pdf_bytes() -> bytes:
    img = Image.new("RGB", (120, 80), color=(255, 255, 255))
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    img_buf.seek(0)

    pdf = FPDF()
    pdf.add_page()
    pdf.image(img_buf, x=10, y=10, w=80)
    return bytes(pdf.output())


def _make_xls_bytes() -> bytes:
    wb = xlwt.Workbook()
    ws = wb.add_sheet("LegacyTasks")
    ws.write(0, 0, "Task")
    ws.write(0, 1, "Status")
    ws.write(0, 2, "Points")
    ws.write(0, 3, "Due_Date")

    date_style = xlwt.XFStyle()
    date_style.num_format_str = "YYYY-MM-DD"

    ws.write(1, 0, "Migrate Legacy")
    ws.write(1, 1, "Done")
    ws.write(1, 2, 8)
    ws.write(1, 3, date(2026, 11, 25), date_style)

    ws2 = wb.add_sheet("Notes")
    ws2.write(0, 0, "Owner")
    ws2.write(0, 1, "Hours")
    ws2.write(1, 0, "Ops")
    ws2.write(1, 1, 12)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "ModernTasks"
    ws.append(["Task", "Status", "Points"])
    ws.append(["Build Charts", "Done", 5])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_image_bytes(fmt: str) -> bytes:
    img = Image.new("RGB", (64, 48), color=(240, 242, 245))
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_real_xls_multisheet_extraction_and_date_handling(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="xls-user@example.com")
    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Legacy Excel"}).json()[
        "id"
    ]

    xls_bytes = _make_xls_bytes()
    resp = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[("files", ("legacy.xls", xls_bytes, "application/vnd.ms-excel"))],
    )
    assert resp.status_code == 201, resp.text
    item = resp.json()["results"][0]
    assert item["accepted"] is True
    assert item["file"]["status"] == "completed"

    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    assert {d["sheet_name"] for d in datasets} == {"LegacyTasks", "Notes"}
    legacy_ds = next(d for d in datasets if d["sheet_name"] == "LegacyTasks")
    detail = client.get(f"/api/v1/datasets/{legacy_ds['id']}", headers=alice).json()
    assert detail["normalized_rows"][0]["due_date"] == "2026-11-25"
    assert detail["normalized_rows"][0]["points"] == 8


def test_digital_bordered_and_borderless_pdf_and_scanned_pdf(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="pdf-user@example.com")
    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "PDF Ingestion"}).json()[
        "id"
    ]

    bordered_pdf = _make_table_pdf_bytes(bordered=True)
    borderless_pdf = _make_table_pdf_bytes(bordered=False)
    scanned_pdf = _make_scanned_pdf_bytes()

    resp = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            ("files", ("bordered.pdf", bordered_pdf, "application/pdf")),
            ("files", ("borderless.pdf", borderless_pdf, "application/pdf")),
            ("files", ("scanned.pdf", scanned_pdf, "application/pdf")),
            ("files", ("broken.pdf", b"%PDF-1.7\ncorrupt-payload", "application/pdf")),
        ],
    )
    assert resp.status_code == 201, resp.text
    by_name = {r["original_filename"]: r for r in resp.json()["results"]}

    assert by_name["bordered.pdf"]["accepted"] is True
    assert by_name["bordered.pdf"]["file"]["status"] == "completed"
    assert by_name["borderless.pdf"]["accepted"] is True
    assert by_name["borderless.pdf"]["file"]["status"] == "completed"
    assert by_name["scanned.pdf"]["accepted"] is True
    assert by_name["scanned.pdf"]["file"]["status"] == "needs_review"
    assert by_name["broken.pdf"]["accepted"] is False

    datasets = client.get(f"/api/v1/projects/{proj_id}/datasets", headers=alice).json()
    assert len(datasets) == 2
    assert all(d["row_count"] == 2 for d in datasets)

    # Scanned PDF also extracts cleanly when Vision adapter is configured
    seen_mimes: list[str] = []

    def vision_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        mime = body["contents"][0]["parts"][1]["inline_data"]["mime_type"]
        seen_mimes.append(mime)
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "tables": [
                                                {
                                                    "table_name": "ScannedTable",
                                                    "columns": ["Team", "Score"],
                                                    "rows": [["Alpha", 10]],
                                                    "confidence": 0.9,
                                                }
                                            ]
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    vision = GeminiVisionExtractionAdapter(
        api_key="test-key", transport=httpx.MockTransport(vision_handler)
    )
    scanned_sheets = parse_pdf_bytes(scanned_pdf, "scanned.pdf", vision_adapter=vision)
    assert len(scanned_sheets) == 1
    assert scanned_sheets[0].raw_rows[0]["Team"] == "Alpha"
    assert seen_mimes == ["image/png"]


def test_all_eight_formats_accepted_and_image_mime_normalized(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="all8@example.com")
    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "All 8"}).json()["id"]

    png_bytes = _make_image_bytes("PNG")
    jpg_bytes = _make_image_bytes("JPEG")
    webp_bytes = _make_image_bytes("WEBP")

    resp = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            ("files", ("a.csv", b"col1,col2\nx,1\n", "text/csv")),
            (
                "files",
                (
                    "b.xlsx",
                    _make_xlsx_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            ),
            ("files", ("c.xls", _make_xls_bytes(), "application/vnd.ms-excel")),
            ("files", ("d.pdf", _make_table_pdf_bytes(bordered=True), "application/pdf")),
            ("files", ("e.png", png_bytes, "image/png")),
            ("files", ("f.jpg", jpg_bytes, "image/jpeg")),
            ("files", ("G.JPEG", jpg_bytes, "application/octet-stream")),
            ("files", ("h.webp", webp_bytes, "image/webp")),
        ],
    )
    assert resp.status_code == 201, resp.text
    results = {r["original_filename"]: r for r in resp.json()["results"]}
    assert len(results) == 8
    rejected = {k: v["error"] for k, v in results.items() if not v["accepted"]}
    assert rejected == {}
    assert results["a.csv"]["file"]["status"] == "completed"
    assert results["b.xlsx"]["file"]["status"] == "completed"
    assert results["c.xls"]["file"]["status"] == "completed"
    assert results["d.pdf"]["file"]["status"] == "completed"
    assert results["G.JPEG"]["file"]["status"] == "needs_review"

    # Verify parse_image_bytes normalizes application/octet-stream to image/jpeg before Gemini API
    captured_mimes: list[str] = []

    def img_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_mimes.append(body["contents"][0]["parts"][1]["inline_data"]["mime_type"])
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "tables": [
                                                {
                                                    "table_name": "Whiteboard",
                                                    "columns": ["Team", "Points"],
                                                    "rows": [["Core", 12]],
                                                    "confidence": 0.72,
                                                    "low_confidence_cells": [
                                                        {
                                                            "row_index": 2,
                                                            "column_name": "Points",
                                                            "reason": "Smudged digit",
                                                        }
                                                    ],
                                                }
                                            ]
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    adapter = GeminiVisionExtractionAdapter(
        api_key="test-key", transport=httpx.MockTransport(img_handler)
    )
    sheets = parse_image_bytes(
        jpg_bytes, "PHOTO.JPEG", "application/octet-stream", vision_adapter=adapter
    )
    assert captured_mimes == ["image/jpeg"]
    assert sheets[0].low_confidence is True
    assert len(sheets[0].extra_warnings) == 1


def test_spoofed_and_bad_formats_still_rejected(client: TestClient) -> None:
    alice = register_and_get_headers(client, email="spoof@example.com")
    proj_id = client.post("/api/v1/projects", headers=alice, json={"name": "Spoof"}).json()["id"]

    jpg_bytes = _make_image_bytes("JPEG")
    resp = client.post(
        f"/api/v1/projects/{proj_id}/files",
        headers=alice,
        files=[
            ("files", ("spoofed.png", jpg_bytes, "image/png")),
            ("files", ("bad.xls", b"not-ole2-header", "application/vnd.ms-excel")),
        ],
    )
    assert resp.status_code == 201
    by_name = {r["original_filename"]: r for r in resp.json()["results"]}
    assert by_name["spoofed.png"]["accepted"] is False
    assert by_name["bad.xls"]["accepted"] is False
