"""Bounded document-to-text conversion; offsets reference the returned text."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from time import monotonic
from zipfile import BadZipFile, ZipFile

from app.core.config import settings
from app.services import ocr

MAX_TEXT_CHARACTERS = 500_000
MAX_PAGES = 200
PAGE_SEPARATOR = "\n\f\n"


class DocumentTextError(ValueError):
    """The uploaded document cannot be safely processed as text."""


class DocumentTextUnavailable(DocumentTextError):
    """Temporary inability to process a document."""


@dataclass(frozen=True)
class PageSource:
    page_number: int
    start_offset: int
    end_offset: int
    text_source: str
    ocr_confidence: float | None = None


@dataclass(frozen=True)
class DocumentText:
    text: str
    sha256: str
    pages: tuple[PageSource, ...] = ()
    warnings: tuple[str, ...] = ()

    def page_for(self, start: int, end: int) -> PageSource | None:
        return next((page for page in self.pages if page.start_offset <= start < end <= page.end_offset), None)


def read_document(file_path: str, expected_sha256: str | None = None) -> DocumentText:
    raw, suffix = read_original(file_path)
    return decode_document(raw, suffix, expected_sha256)


def read_original(file_path: str) -> tuple[bytes, str]:
    root = Path(settings.UPLOAD_DIR).resolve()
    path = Path(file_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise DocumentTextError("Document is not in the configured evidence directory.")
    if path.stat().st_size > settings.MAX_FILE_SIZE_BYTES:
        raise DocumentTextError("Document exceeds the upload size limit.")
    with path.open("rb") as file:
        raw = file.read(settings.MAX_FILE_SIZE_BYTES + 1)
    if len(raw) > settings.MAX_FILE_SIZE_BYTES:
        raise DocumentTextError("Document exceeds the upload size limit.")
    return raw, path.suffix.lower()


def decode_document(raw: bytes, suffix: str, expected_sha256: str | None = None) -> DocumentText:
    """Convert bounded uploaded bytes, without persisting a preview on disk."""
    if len(raw) > settings.MAX_FILE_SIZE_BYTES:
        raise DocumentTextError("Document exceeds the upload size limit.")
    suffix = suffix.lower()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise DocumentTextError("Evidence content differs from the original uploaded file.")
    if suffix in {".pdf", ".png", ".jpg", ".jpeg"}:
        try:
            return _paged_document(raw, suffix, digest)
        except ocr.OcrUnavailable as exc:
            raise DocumentTextUnavailable(str(exc)) from exc
        except ocr.OcrError as exc:
            raise DocumentTextError(str(exc)) from exc
    if suffix in {".txt", ".csv", ".json", ".log"}:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentTextError("Text files must use UTF-8 encoding.") from exc
    elif suffix == ".docx":
        from docx import Document

        try:
            with ZipFile(BytesIO(raw)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 50_000_000:
                    raise DocumentTextError("Expanded DOCX exceeds the processing limit.")
            document = Document(BytesIO(raw))
            parts = []
            for block in document.iter_inner_content():
                if hasattr(block, "text"):
                    parts.append(block.text)
                else:
                    parts.extend("\t".join(cell.text for cell in row.cells) for row in block.rows)
            text = "\n".join(parts)
        except (BadZipFile, KeyError) as exc:
            raise DocumentTextError("DOCX could not be read.") from exc
    else:
        raise DocumentTextError("Supported files are TXT, PDF, DOCX, PNG, JPEG, CSV, JSON and LOG.")
    if not text.strip():
        raise DocumentTextError("No readable text found.")
    if len(text) > MAX_TEXT_CHARACTERS:
        raise DocumentTextError("Extracted text exceeds 500,000 characters.")
    return DocumentText(text=text, sha256=digest)


def _paged_document(raw: bytes, suffix: str, digest: str) -> DocumentText:
    deadline = monotonic() + ocr.OCR_BUDGET_SECONDS
    digital_pages = _read_pdf_text(raw) if suffix == ".pdf" else [""]
    if sum(not text.strip() for text in digital_pages) > ocr.MAX_SCAN_PAGES:
        raise DocumentTextError("Split this PDF into files with no more than 30 scanned pages each.")
    parts: list[str] = []
    pages: list[PageSource] = []
    warnings: list[str] = []
    offset = 0
    for index, text in enumerate(digital_pages):
        confidence = None
        source = "embedded"
        if not text.strip():
            png = ocr.render_pdf_page(raw, index) if suffix == ".pdf" else ocr.read_image(raw, suffix)
            recognized = ocr.recognize(png, settings.OCR_EXECUTABLE, deadline)
            text = recognized.text
            confidence = recognized.confidence
            source = "ocr"
            if not text.strip():
                warnings.append(f"Page {index + 1}: OCR found no readable text. Check the original page.")
            elif confidence is None or confidence < 0.8:
                warnings.append(f"Page {index + 1}: OCR confidence is low or unavailable. Check the original page.")
        end = offset + len(text)
        if end > MAX_TEXT_CHARACTERS:
            raise DocumentTextError("Extracted text exceeds 500,000 characters.")
        pages.append(PageSource(index + 1, offset, end, source, confidence))
        parts.append(text)
        offset = end + len(PAGE_SEPARATOR)
    if not any(part.strip() for part in parts):
        raise DocumentTextError("No readable text found. Try a clearer scan.")
    if any(page.text_source == "ocr" for page in pages):
        warnings.insert(0, "OCR text can contain errors. Confirm scanned mentions against the original before using them.")
    return DocumentText(PAGE_SEPARATOR.join(parts), digest, tuple(pages), tuple(warnings))


def _read_pdf_text(raw: bytes) -> list[str]:
    if not raw.startswith(b"%PDF-"):
        raise DocumentTextError("PDF could not be read: invalid file signature.")
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted:
            raise DocumentTextError("Encrypted PDFs must be decrypted before upload.")
        if len(reader.pages) > MAX_PAGES:
            raise DocumentTextError("PDF exceeds the 200-page processing limit.")
        parts = []
        size = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            size += len(text)
            if size > MAX_TEXT_CHARACTERS:
                raise DocumentTextError("Extracted text exceeds 500,000 characters.")
            parts.append(text)
        return parts
    except (PyPdfError, ValueError, RecursionError) as exc:
        if isinstance(exc, DocumentTextError):
            raise
        raise DocumentTextError("PDF could not be read.") from exc
