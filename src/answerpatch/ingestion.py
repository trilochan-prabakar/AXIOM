"""Safe, deterministic text extraction for supported V1 document formats."""
from __future__ import annotations

from pathlib import Path
import os
from io import BytesIO

SUPPORTED_SUFFIXES = {".txt", ".md", ".pdf", ".docx"}
MAX_DOCUMENT_BYTES = 25 * 1024 * 1024


def read_document(path: str | Path) -> str:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {suffix or '(none)'}")
    if not file_path.is_file():
        raise ValueError(f"Document does not exist: {file_path}")
    if file_path.stat().st_size > MAX_DOCUMENT_BYTES:
        raise ValueError("Document exceeds the 25 MiB V1 upload limit")
    if suffix in {".txt", ".md"}:
        content = file_path.read_text(encoding="utf-8-sig")
    elif suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(file_path), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported")
        if len(reader.pages) > 100:
            raise ValueError("PDF exceeds the 100-page extraction limit")
        page_text = [page.extract_text() or "" for page in reader.pages]
        if os.getenv("ANSWERPATCH_OCR_ENABLED", "false").lower() == "true":
            empty_pages = [index for index, text in enumerate(page_text) if not text.strip()]
            if empty_pages:
                try:
                    import fitz
                    import pytesseract
                    from PIL import Image
                except ImportError as exc:
                    raise ValueError("OCR is enabled but optional OCR dependencies are not installed") from exc
                try:
                    with fitz.open(str(file_path)) as pdf:
                        for index in empty_pages:
                            pixmap = pdf.load_page(index).get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                            with Image.open(BytesIO(pixmap.tobytes("png"))) as image:
                                page_text[index] = pytesseract.image_to_string(image)
                except Exception as exc:
                    raise ValueError("OCR processing failed; check the PDF and Tesseract installation") from exc
        content = "\n".join(page_text)
    else:
        from docx import Document
        doc = Document(str(file_path))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text.strip() for cell in row.cells))
        content = "\n".join(parts)
    if not content.strip():
        raise ValueError(f"No extractable text found in document: {file_path}")
    return content


def read_directory(path: str | Path) -> list[tuple[str, str]]:
    root = Path(path)
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")
    return [
        (item.stem, read_document(item))
        for item in sorted(root.rglob("*"))
        if item.is_file() and item.suffix.lower() in SUPPORTED_SUFFIXES
    ]
