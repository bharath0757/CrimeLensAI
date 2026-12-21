"""Local OCR for printed FIRs. Never send evidence to an external OCR provider."""

import csv
import math
import os
import subprocess
from dataclasses import dataclass
from io import BytesIO, StringIO
from threading import BoundedSemaphore, Lock
from time import monotonic

from PIL import Image, ImageOps, UnidentifiedImageError
from pypdfium2 import PdfDocument, PdfiumError

OCR_LANGUAGES = "eng+tel+hin"
MAX_OCR_PIXELS = 12_000_000
MAX_SCAN_PAGES = 30
OCR_BUDGET_SECONDS = 75
_ocr_slots = BoundedSemaphore(2)
# PDFium requires serialization even across independent documents in one process.
_pdfium_lock = Lock()


class OcrError(ValueError):
    """Input that could not be safely converted to text."""


class OcrUnavailable(OcrError):
    """Retryable OCR capacity or configuration failure."""


@dataclass(frozen=True)
class OcrText:
    text: str
    confidence: float | None


def render_pdf_page(raw: bytes, page_index: int) -> bytes:
    """Render a page at up to 300 DPI, bounded by pixels and edge length."""
    try:
        with _pdfium_lock, PdfDocument(raw) as document:
            page = document[page_index]
            try:
                width, height = page.get_size()
                if not all(math.isfinite(edge) and edge > 0 for edge in (width, height)):
                    raise OcrError("PDF page has invalid dimensions.")
                scale = min(300 / 72, math.sqrt(MAX_OCR_PIXELS / (width * height)), 5000 / max(width, height))
                bitmap = page.render(scale=scale)
                try:
                    with bitmap.to_pil() as image:
                        return _png(image)
                finally:
                    bitmap.close()
            finally:
                page.close()
    except (PdfiumError, ValueError, OverflowError) as exc:
        raise OcrError("Scanned PDF page could not be rendered.") from exc


def read_image(raw: bytes, suffix: str) -> bytes:
    expected = "PNG" if suffix == ".png" else "JPEG"
    try:
        with Image.open(BytesIO(raw), formats=[expected]) as image:
            if image.width * image.height > MAX_OCR_PIXELS or getattr(image, "n_frames", 1) != 1:
                raise OcrError("Upload one image per file, up to 12 megapixels.")
            with ImageOps.exif_transpose(image) as oriented:
                return _png(oriented)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise OcrError("Image could not be read as a supported PNG or JPEG.") from exc


def _png(image: Image.Image) -> bytes:
    with BytesIO() as output:
        # Compositing over white prevents transparent scan backgrounds becoming black.
        with image.convert("RGBA") as rgba, Image.new("RGBA", rgba.size, "white") as white:
            white.alpha_composite(rgba)
            with white.convert("L") as gray:
                gray.save(output, format="PNG")
        return output.getvalue()


def recognize(png: bytes, executable: str, deadline: float) -> OcrText:
    timeout = min(25, deadline - monotonic())
    if timeout <= 0:
        raise OcrError("OCR exceeded the document processing limit. Split the scan and retry.")
    if not _ocr_slots.acquire(blocking=False):
        raise OcrUnavailable("Scan processing is busy. Retry shortly.")
    try:
        result = subprocess.run(
            [executable, "stdin", "stdout", "-l", OCR_LANGUAGES, "--psm", "3", "tsv"],
            input=png, capture_output=True, timeout=timeout,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"},
        )
    except OSError as exc:
        raise OcrUnavailable("OCR is unavailable. Check the configured OCR installation.") from exc
    except subprocess.TimeoutExpired as exc:
        raise OcrError("A scanned page timed out during OCR. Try a clearer or smaller scan.") from exc
    finally:
        _ocr_slots.release()
    # Tesseract can exit successfully when only some requested languages loaded.
    if result.returncode != 0 or b"Failed loading language" in result.stderr:
        raise OcrUnavailable("OCR failed to initialize all three language models.")
    return _read_words(result.stdout)


def _read_words(tsv: bytes) -> OcrText:
    lines: dict[tuple[str, ...], list[str]] = {}
    weighted_score = 0.0
    scored_characters = 0
    try:
        for word in csv.DictReader(StringIO(tsv.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE):
            value = (word.get("text") or "").strip()
            if word["level"] != "5" or not value:
                continue
            line = tuple(word[field] for field in ("page_num", "block_num", "par_num", "line_num"))
            lines.setdefault(line, []).append(value)
            score = float(word["conf"])
            if 0 <= score <= 100:
                weighted_score += score * len(value)
                scored_characters += len(value)
    except (KeyError, TypeError, ValueError) as exc:
        raise OcrUnavailable("OCR returned an invalid response.") from exc
    confidence = round(weighted_score / (100 * scored_characters), 3) if scored_characters else None
    return OcrText("\n".join(" ".join(words) for words in lines.values()), confidence)
