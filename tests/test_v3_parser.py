from docx import Document
import pytest

from answerpatch.parser import read_document_isolated


def test_isolated_parser_reads_text_and_docx(tmp_path):
    text_path = tmp_path / "policy.txt"
    text_path.write_text("Retention is 30 days.", encoding="utf-8")
    assert read_document_isolated(text_path) == "Retention is 30 days."

    docx_path = tmp_path / "policy.docx"
    document = Document()
    document.add_paragraph("Backups run nightly.")
    document.save(docx_path)
    assert read_document_isolated(docx_path) == "Backups run nightly."


def test_isolated_parser_enforces_wall_clock_deadline(tmp_path):
    path = tmp_path / "policy.txt"
    path.write_text("A valid document.", encoding="utf-8")
    with pytest.raises(ValueError, match="processing time limit"):
        read_document_isolated(path, timeout_seconds=0.001)


def test_isolated_parser_returns_parser_errors(tmp_path):
    path = tmp_path / "empty.txt"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="No extractable text"):
        read_document_isolated(path)
