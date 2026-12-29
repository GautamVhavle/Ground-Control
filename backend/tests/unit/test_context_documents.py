"""Unit tests for document text extraction (text, Word, PDF)."""

from __future__ import annotations

import sys
import zipfile
from typing import TYPE_CHECKING

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from groundcontrol.context import ContextError, _documents
from groundcontrol.context._documents import decode_text, extract_document

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit

_OPEN_KEY = "pw"
_OWNER_KEY = "owner"
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _write_docx(path: Path, paragraphs: list[list[str]]) -> Path:
    body = "".join(
        "<w:p>" + "".join(f"<w:r><w:t>{run}</w:t></w:r>" for run in runs) + "</w:p>"
        for runs in paragraphs
    )
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{_W}"><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", xml)
    return path


def _write_blank_pdf(path: Path, pages: int = 1, *, password: str | None = None) -> Path:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    if password is not None:
        writer.encrypt(password)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


class TestDecodeText:
    def test_utf8_bom(self) -> None:
        assert decode_text(b"\xef\xbb\xbfh\xc3\xa9") == "hé"

    def test_utf16_le_bom(self) -> None:
        assert decode_text("héllo".encode("utf-16")) == "héllo"

    def test_utf16_be_bom(self) -> None:
        assert decode_text(b"\xfe\xff" + "hi".encode("utf-16-be")) == "hi"

    def test_plain_utf8(self) -> None:
        assert decode_text("naïve ✓".encode()) == "naïve ✓"

    def test_cp1252_fallback(self) -> None:
        assert decode_text("café €5".encode("cp1252")) == "café €5"


class TestExtractText:
    def test_txt(self, tmp_path: Path) -> None:
        path = tmp_path / "notes.TXT"
        path.write_bytes(b"  hello world \n")
        document = extract_document(path)
        assert document.name == "notes.TXT"
        assert document.text == "hello world"
        assert not document.truncated
        assert document.pages is None

    def test_python_file(self, tmp_path: Path) -> None:
        path = tmp_path / "script.py"
        path.write_text("print('x')\n", encoding="utf-8")
        assert extract_document(path).text == "print('x')"

    def test_truncation_with_budget(self, tmp_path: Path) -> None:
        path = tmp_path / "long.md"
        path.write_text("abcdefghij", encoding="utf-8")
        document = extract_document(path, budget_chars=4)
        assert document.text == "abcd"
        assert document.truncated

    def test_exact_budget_not_truncated(self, tmp_path: Path) -> None:
        path = tmp_path / "exact.txt"
        path.write_text("abcd", encoding="utf-8")
        assert not extract_document(path, budget_chars=4).truncated

    def test_empty_text_file(self, tmp_path: Path) -> None:
        path = tmp_path / "empty.txt"
        path.write_text("   \n\t", encoding="utf-8")
        with pytest.raises(ContextError, match="no extractable text"):
            extract_document(path)

    def test_unsupported_extension(self, tmp_path: Path) -> None:
        path = tmp_path / "program.exe"
        path.write_bytes(b"MZ")
        with pytest.raises(ContextError, match="not a supported document type"):
            extract_document(path)

    def test_missing_file(self, tmp_path: Path) -> None:
        with pytest.raises(ContextError, match="not accessible"):
            extract_document(tmp_path / "gone.txt")

    def test_too_large(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_documents, "MAX_DOCUMENT_BYTES", 5)
        path = tmp_path / "big.txt"
        path.write_text("0123456789", encoding="utf-8")
        with pytest.raises(ContextError, match="too large"):
            extract_document(path)

    def test_unreadable_directory_named_like_text(self, tmp_path: Path) -> None:
        path = tmp_path / "folder.txt"
        path.mkdir()
        with pytest.raises(ContextError, match="could not be read"):
            extract_document(path)


class TestExtractDocx:
    def test_paragraphs_joined(self, tmp_path: Path) -> None:
        path = _write_docx(tmp_path / "memo.docx", [["Hello ", "world"], [" "], ["Second para"]])
        document = extract_document(path)
        assert document.text == "Hello world\nSecond para"
        assert document.pages is None

    def test_not_a_zip(self, tmp_path: Path) -> None:
        path = tmp_path / "broken.docx"
        path.write_bytes(b"not a zip")
        with pytest.raises(ContextError, match="Word document"):
            extract_document(path)

    def test_missing_document_xml(self, tmp_path: Path) -> None:
        path = tmp_path / "odd.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("other.xml", "<x/>")
        with pytest.raises(ContextError, match="Word document"):
            extract_document(path)

    def test_invalid_xml(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", "<w:document")
        with pytest.raises(ContextError, match="Word document"):
            extract_document(path)

    def test_empty_docx(self, tmp_path: Path) -> None:
        path = _write_docx(tmp_path / "empty.docx", [])
        with pytest.raises(ContextError, match="no extractable text"):
            extract_document(path)


class TestExtractPdf:
    def test_blank_pdf_has_no_text(self, tmp_path: Path) -> None:
        path = _write_blank_pdf(tmp_path / "blank.pdf", pages=2)
        with pytest.raises(ContextError, match="no extractable text"):
            extract_document(path)

    def test_encrypted_pdf(self, tmp_path: Path) -> None:
        path = _write_blank_pdf(tmp_path / "secret.pdf", password=_OPEN_KEY)
        with pytest.raises(ContextError, match="password protected"):
            extract_document(path)

    def test_owner_password_only_pdf_is_accepted(self, tmp_path: Path) -> None:
        path = _write_text_pdf(
            tmp_path / "restricted.pdf", ["Readable text"], user_key="", owner_key=_OWNER_KEY
        )
        document = extract_document(path)
        assert "Readable text" in document.text
        assert document.pages == 1

    def test_user_password_text_pdf_is_rejected(self, tmp_path: Path) -> None:
        path = _write_text_pdf(
            tmp_path / "locked.pdf", ["Hidden text"], user_key=_OPEN_KEY, owner_key=_OWNER_KEY
        )
        with pytest.raises(ContextError, match="password protected"):
            extract_document(path)

    def test_corrupt_pdf(self, tmp_path: Path) -> None:
        path = tmp_path / "corrupt.pdf"
        path.write_bytes(b"%PDF-1.7\nthis is not really a pdf")
        with pytest.raises(ContextError):
            extract_document(path)

    def test_missing_pypdf(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        path = _write_blank_pdf(tmp_path / "doc.pdf")
        monkeypatch.setitem(sys.modules, "pypdf", None)
        with pytest.raises(ContextError, match="not installed"):
            extract_document(path)

    def test_text_pdf(self, tmp_path: Path) -> None:
        path = _write_text_pdf(tmp_path / "doc.pdf", ["Hello PDF", "Second page"])
        document = extract_document(path)
        assert "Hello PDF" in document.text
        assert "Second page" in document.text
        assert document.pages == 2
        assert not document.truncated

    def test_page_limit_marks_truncated(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = _write_text_pdf(tmp_path / "pages.pdf", ["Alpha", "Beta", "Gamma"])
        monkeypatch.setattr(_documents, "MAX_PDF_PAGES", 2)
        document = extract_document(path)
        assert document.pages == 3
        assert document.truncated
        assert "Alpha" in document.text
        assert "Gamma" not in document.text


def _write_text_pdf(
    path: Path,
    pages: list[str],
    *,
    user_key: str | None = None,
    owner_key: str | None = None,
) -> Path:
    writer = PdfWriter()
    font = writer._add_object(  # pyright: ignore[reportPrivateUsage]
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    for text in pages:
        page = writer.add_blank_page(width=300, height=200)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(  # pyright: ignore[reportPrivateUsage]
            stream
        )
    if user_key is not None:
        writer.encrypt(user_key, owner_key)
    with path.open("wb") as handle:
        writer.write(handle)
    return path
