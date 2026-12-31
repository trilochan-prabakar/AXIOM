import pytest
from docx import Document
from pypdf import PdfWriter

from answerpatch.ingestion import read_document, read_directory


def test_reads_text_and_markdown(tmp_path):
    (tmp_path / "policy.txt").write_text("Support is open.", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes", encoding="utf-8")
    assert read_document(tmp_path / "policy.txt") == "Support is open."
    assert len(read_directory(tmp_path)) == 2


def test_reads_docx_paragraphs_and_tables(tmp_path):
    path = tmp_path / "policy.docx"
    doc = Document()
    doc.add_paragraph("Support is open weekdays.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Response"
    table.cell(0, 1).text = "Two days"
    doc.save(path)
    content = read_document(path)
    assert "Support is open weekdays." in content
    assert "Response | Two days" in content


def test_reads_text_pdf_or_rejects_empty_pdf(tmp_path):
    path = tmp_path / "empty.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as stream:
        writer.write(stream)
    with pytest.raises(ValueError, match="No extractable text"):
        read_document(path)


def test_rejects_unsupported_empty_and_missing_files(tmp_path):
    unsupported = tmp_path / "scan.csv"
    unsupported.write_text("not parsed", encoding="utf-8")
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        read_document(unsupported)
    with pytest.raises(ValueError):
        read_document(empty)
    with pytest.raises(ValueError):
        read_document(tmp_path / "missing.txt")



def test_rejects_docx_with_extreme_compression_ratio(tmp_path):
    import zipfile

    path = tmp_path / "compressed-bomb.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "A" * 1_000_000)
    with pytest.raises(ValueError, match="compression ratio"):
        read_document(path)


def test_rejects_docx_with_unsafe_package_path(tmp_path):
    import zipfile

    path = tmp_path / "unsafe-path.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<document/>")
        archive.writestr("../outside.xml", "not extracted")
    with pytest.raises(ValueError, match="unsafe or duplicate"):
        read_document(path)


def test_rejects_docx_missing_required_package_parts(tmp_path):
    import zipfile

    path = tmp_path / "incomplete.docx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
    with pytest.raises(ValueError, match="missing required"):
        read_document(path)

def test_optional_pdf_ocr_is_explicit_and_returns_extracted_text(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    path = tmp_path / "scanned.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as handle:
        writer.write(handle)

    class FakePixmap:
        def tobytes(self, image_format):
            assert image_format == "png"
            return b"fake-png"

    class FakePage:
        def get_pixmap(self, **kwargs):
            return FakePixmap()

    class FakePDF:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def load_page(self, index):
            assert index == 0
            return FakePage()

    class FakeImage:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setenv("ANSWERPATCH_OCR_ENABLED", "true")
    monkeypatch.setitem(sys.modules, "fitz", SimpleNamespace(open=lambda filename: FakePDF(), Matrix=lambda *args: object()))
    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=lambda image: "Scanned policy text."))
    monkeypatch.setitem(sys.modules, "PIL", SimpleNamespace(Image=SimpleNamespace(open=lambda data: FakeImage())))
    assert read_document(path) == "Scanned policy text."
