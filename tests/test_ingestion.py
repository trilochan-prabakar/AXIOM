import pytest

from answerpatch.ingestion import read_document, read_directory


def test_reads_text_and_markdown(tmp_path):
    (tmp_path / "policy.txt").write_text("Support is open.", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes", encoding="utf-8")
    assert read_document(tmp_path / "policy.txt") == "Support is open."
    assert len(read_directory(tmp_path)) == 2


def test_rejects_unsupported_and_empty_files(tmp_path):
    pdf = tmp_path / "scan.pdf"
    pdf.write_text("not parsed", encoding="utf-8")
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        read_document(pdf)
    with pytest.raises(ValueError):
        read_document(empty)
