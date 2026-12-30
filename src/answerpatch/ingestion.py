"""Safe, deterministic text extraction for supported V1 document formats."""
from __future__ import annotations

from pathlib import Path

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
        content = "\n".join(page.extract_text() or "" for page in reader.pages)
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
