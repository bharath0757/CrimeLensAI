"""Exercise the real raster renderer and the three bundled OCR language packs."""

import hashlib
import os
import shutil
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont, features
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from app.services import ocr
from app.services.document_text import DocumentTextUnavailable, decode_document

FONT_DIR = Path("/usr/share/fonts/truetype/noto")


@pytest.mark.parametrize(
    ("font", "line", "script"),
    [
        ("NotoSans-Regular.ttf", "Complaint about the missing vehicle", ("a", "z")),
        ("NotoSansTelugu-Regular.ttf", "ఫిర్యాదు మరియు వాహనం వివరాలు", ("\u0c00", "\u0c7f")),
        ("NotoSansDevanagari-Regular.ttf", "शिकायत और वाहन का विवरण", ("\u0900", "\u097f")),
    ],
)
def test_mixed_pdf_reads_scan_and_keeps_physical_page_offsets(font, line, script):
    font_file = FONT_DIR / font
    if not (shutil.which("tesseract") and font_file.exists() and features.check("raqm")):
        if os.environ.get("REQUIRE_REAL_OCR") == "1":
            pytest.fail("The container OCR integration tests require Tesseract, Noto fonts and RAQM.")
        pytest.skip("Run with the case-api test container for real OCR and Indic fonts.")
    scan = BytesIO()
    with Image.new("RGB", (1500, 650), "white") as image:
        draw = ImageDraw.Draw(image)
        draw.text((100, 140), line, fill="black", font=ImageFont.truetype(str(font_file), 58))
        draw.text((100, 265), "Phone: 9123456789", fill="black", font=ImageFont.truetype(str(FONT_DIR / "NotoSans-Regular.ttf"), 58))
        image.save(scan, format="PDF", resolution=170)
    digital = BytesIO()
    canvas = Canvas(digital)
    canvas.drawString(60, 700, "Digital FIR cover sheet")
    canvas.save()
    writer = PdfWriter()
    writer.append(digital)
    writer.append(scan)
    mixed = BytesIO()
    writer.write(mixed)
    raw = mixed.getvalue()
    source = decode_document(raw, ".pdf")
    assert source.sha256 == hashlib.sha256(raw).hexdigest()
    assert [page.text_source for page in source.pages] == ["embedded", "ocr"]
    start = source.text.index("9123456789")
    page = source.page_for(start, start + 10)
    assert page == source.pages[1]
    assert page.page_number == 2
    assert page.ocr_confidence is not None
    scan_text = source.text[page.start_offset:page.end_offset]
    assert sum(script[0] <= char <= script[1] for char in scan_text) >= 8
    assert source.warnings


def test_ocr_fails_closed_when_one_language_model_cannot_load(monkeypatch):
    def incomplete(*args, **kwargs):
        assert args[0][4] == "eng+tel+hin"
        return ocr.subprocess.CompletedProcess(args[0], 0, b"", b"Failed loading language 'tel'")

    monkeypatch.setattr(ocr.subprocess, "run", incomplete)
    image = BytesIO()
    with Image.new("L", (32, 32), 255) as bitmap:
        bitmap.save(image, format="PNG")
    with pytest.raises(DocumentTextUnavailable, match="all three language"):
        decode_document(image.getvalue(), ".png")


def test_export_embeds_both_indic_fonts(client, admin_auth_headers):
    if not (FONT_DIR / "NotoSansTelugu-Regular.ttf").exists():
        pytest.skip("The case-api container bundles the report fonts.")
    # The seeded demo has audit entries; attach the multilingual title to its report.
    case_id = "DEMO-FIR-001"
    original = client.get(f"/api/v1/cases/{case_id}", headers=admin_auth_headers).json()
    updated = client.put(
        f"/api/v1/cases/{case_id}", headers=admin_auth_headers,
        json={"title": "FIR शिकायत ఫిర్యాదు", "description": "Witness विवरण వివరాలు"},
    )
    assert updated.status_code == 200
    try:
        result = client.get(f"/api/v1/cases/{case_id}/evidence-report.pdf", headers=admin_auth_headers)
        assert result.status_code == 200
        reader = PdfReader(BytesIO(result.content))
        fonts = {
            str(font.get_object()["/BaseFont"])
            for page in reader.pages
            for font in page["/Resources"]["/Font"].get_object().values()
        }
        assert any("NotoSansDevanagari" in name for name in fonts)
        assert any("NotoSansTelugu" in name for name in fonts)
    finally:
        client.put(
            f"/api/v1/cases/{case_id}", headers=admin_auth_headers,
            json={"title": original["title"], "description": original["description"]},
        ).raise_for_status()
