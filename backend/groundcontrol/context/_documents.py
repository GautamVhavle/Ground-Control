"""Extract plain text from copied documents (text/code files, PDF, Word)."""

from __future__ import annotations

import zipfile
from typing import TYPE_CHECKING, Final
from xml.etree import ElementTree as ET

from loguru import logger

from groundcontrol.context._types import ContextError, DocumentAttachment

if TYPE_CHECKING:
    from pathlib import Path

MAX_DOCUMENT_BYTES: Final = 20 * 1024 * 1024
MAX_DOCUMENT_CHARS: Final = 40_000
MAX_PDF_PAGES: Final = 30

TEXT_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {
        ".txt", ".md", ".markdown", ".rst", ".csv", ".tsv", ".json", ".log", ".yaml", ".yml",
        ".xml", ".html", ".htm", ".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".kt", ".c",
        ".h", ".cpp", ".hpp", ".cs", ".go", ".rs", ".rb", ".php", ".swift", ".sql", ".ps1",
        ".sh", ".bat", ".ini", ".toml", ".cfg", ".conf",
    }
)  # fmt: skip
IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
)
PDF_EXTENSION: Final = ".pdf"
DOCX_EXTENSION: Final = ".docx"
DOCUMENT_EXTENSIONS: Final = TEXT_EXTENSIONS | {PDF_EXTENSION, DOCX_EXTENSION}

_WORD_NS: Final = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def decode_text(data: bytes) -> str:
    """Decode text bytes: BOM-marked UTF-8/UTF-16 first, then UTF-8, then cp1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _pdf_text(path: Path) -> tuple[str, int]:
    try:
        from pypdf import PasswordType, PdfReader
        from pypdf.errors import PdfReadError
    except ImportError as exc:
        raise ContextError("PDF support is not installed") from exc
    try:
        reader = PdfReader(str(path))
        # PDFs with only an owner password (e.g. print-restricted) open with an empty password.
        if reader.is_encrypted and reader.decrypt("") == PasswordType.NOT_DECRYPTED:
            raise ContextError(f"{path.name} is password protected")
        pages = reader.pages[:MAX_PDF_PAGES]
        text = "\n\n".join(page.extract_text() or "" for page in pages)
        return text, len(reader.pages)
    except (PdfReadError, OSError, ValueError, KeyError) as exc:
        raise ContextError(f"{path.name} could not be read as a PDF") from exc


def _docx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml")
        root = ET.fromstring(xml)  # noqa: S314 - local file the user copied
    except (zipfile.BadZipFile, KeyError, OSError, ET.ParseError) as exc:
        raise ContextError(f"{path.name} could not be read as a Word document") from exc
    paragraphs = [
        "".join(node.text or "" for node in paragraph.iter(f"{_WORD_NS}t"))
        for paragraph in root.iter(f"{_WORD_NS}p")
    ]
    return "\n".join(p for p in paragraphs if p.strip())


def extract_document(path: Path, budget_chars: int = MAX_DOCUMENT_CHARS) -> DocumentAttachment:
    """Return the text of *path*, truncated to *budget_chars*.

    Raises:
        ContextError: If the file type is unsupported, too large, or unreadable.
    """
    suffix = path.suffix.lower()
    if suffix not in DOCUMENT_EXTENSIONS:
        raise ContextError(f"{path.name} is not a supported document type")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ContextError(f"{path.name} is not accessible") from exc
    if size > MAX_DOCUMENT_BYTES:
        raise ContextError(f"{path.name} is too large")

    pages: int | None = None
    if suffix == PDF_EXTENSION:
        text, pages = _pdf_text(path)
    elif suffix == DOCX_EXTENSION:
        text = _docx_text(path)
    else:
        try:
            text = decode_text(path.read_bytes())
        except OSError as exc:
            raise ContextError(f"{path.name} could not be read") from exc

    text = text.strip()
    truncated = len(text) > budget_chars or (pages is not None and pages > MAX_PDF_PAGES)
    if not text:
        raise ContextError(f"{path.name} contains no extractable text")
    logger.debug("Document extracted", suffix=suffix, chars=len(text), truncated=truncated)
    return DocumentAttachment(path.name, text[:budget_chars], truncated=truncated, pages=pages)
