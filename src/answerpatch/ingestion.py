"""Document ingestion helpers for plain-text V1 sources."""
from __future__ import annotations

from pathlib import Path


SUPPORTED_SUFFIXES = {".txt", ".md"}


def read_document(path: str | Path) -> str:
    file_path = Path(path)
    if file_path.suffix.lower() not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type: {file_path.suffix}. V1 supports TXT and Markdown.")
    content = file_path.read_text(encoding="utf-8")
    if not content.strip():
        raise ValueError(f"Document is empty: {file_path}")
    return content


def read_directory(path: str | Path) -> list[tuple[str, str]]:
    root = Path(path)
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")
    return [(item.stem, read_document(item)) for item in sorted(root.rglob("*"))
            if item.is_file() and item.suffix.lower() in SUPPORTED_SUFFIXES]
