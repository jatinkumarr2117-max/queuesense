"""In-memory OCR extraction for patient-provided slips.

Uploaded files are never persisted. OCR output is untrusted draft text and must
be checked against the original document by the patient/clinician.
"""
from io import BytesIO
import os

import fitz
from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 5
MAX_EXTRACTED_CHARS = 12000


def _ocr_image(image):
    try:
        import pytesseract
        return pytesseract.image_to_string(
            ImageOps.grayscale(image),
            lang=os.getenv('QS_TESSERACT_LANG', 'eng')
        )
    except ImportError as exc:
        raise RuntimeError("Install pytesseract to OCR image-based slips.") from exc
    except Exception as exc:
        if exc.__class__.__name__ == "TesseractNotFoundError":
            raise RuntimeError(
                "Tesseract OCR is not installed or not on PATH. Install it and restart the backend."
            ) from exc
        raise


def extract_document_text(content, filename="upload"):
    if not content:
        raise ValueError("The uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("The file exceeds the 5 MB upload limit.")

    if content.startswith(b"%PDF"):
        try:
            document = fitz.open(stream=content, filetype="pdf")
        except Exception as exc:
            raise ValueError("The PDF file could not be opened.") from exc

        if document.page_count > MAX_PDF_PAGES:
            raise ValueError("PDF slips may contain no more than 5 pages.")

        extracted = []
        for page in document:
            if page.rect.width * page.rect.height > 2_000_000:
                raise ValueError("A PDF page is too large to process safely.")
            text = page.get_text("text").strip()
            if not text:
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.open(BytesIO(pixmap.tobytes("png")))
                text = _ocr_image(image).strip()
            if text:
                extracted.append(text)
        result = "\n\n".join(extracted)
    elif content.startswith(b"\x89PNG\r\n\x1a\n") or content.startswith(b"\xff\xd8\xff"):
        try:
            image = Image.open(BytesIO(content))
            if image.width * image.height > 25_000_000:
                raise ValueError("The image dimensions exceed the safe processing limit.")
            image = image.convert("RGB")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("The image file could not be opened.") from exc
        result = _ocr_image(image).strip()
    else:
        raise ValueError("Upload a PDF, PNG, or JPEG image.")

    result = result[:MAX_EXTRACTED_CHARS].strip()
    if not result:
        raise ValueError(
            "No readable text was found. Enter the complaint manually."
        )
    return result
