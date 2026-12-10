"""Unit tests for document text extraction, hashing, and overlapping chunking."""

from pathlib import Path
import uuid

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
import pytest

from app.ai.rag.document_processor import chunk_text, compute_sha256, extract_text
from app.core.exceptions import FileValidationError


def _write_minimal_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)


def test_extract_text_supports_txt_md_pdf_and_rejects_empty(tmp_path: Path) -> None:
    """TXT, MD, and PDF extraction succeed; empty or corrupted documents raise FileValidationError."""
    txt_file = tmp_path / "guide.txt"
    txt_file.write_text("Restart worker pool safely.", encoding="utf-8")
    assert extract_text(txt_file, "txt") == "Restart worker pool safely."
    assert len(compute_sha256(txt_file)) == 64

    md_file = tmp_path / "runbook.md"
    md_file.write_text("# Title\n\nCheck database locks.", encoding="utf-8")
    assert "Check database locks." in extract_text(md_file, "md")

    pdf_file = tmp_path / "runbook.pdf"
    _write_minimal_pdf(pdf_file, "Database pool recovery steps")
    assert "Database pool recovery steps" in extract_text(pdf_file, "pdf")

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("   \n\t  ", encoding="utf-8")
    with pytest.raises(FileValidationError):
        extract_text(empty_file, "txt")

    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"not a pdf")
    with pytest.raises(FileValidationError):
        extract_text(corrupt_pdf, "pdf")


def test_chunk_text_preserves_short_docs_and_applies_overlap() -> None:
    """Short documents stay a single chunk; long documents split with configured token overlap."""
    doc_id = uuid.uuid4()
    short_chunks = chunk_text("short text body", doc_id, "short.txt", "txt", 500, 75)
    assert len(short_chunks) == 1
    assert short_chunks[0].chunk_index == 0
    assert short_chunks[0].filename == "short.txt"

    tokens = [f"tok{i}" for i in range(120)]
    long_text = " ".join(tokens)
    chunks = chunk_text(long_text, doc_id, "long.md", "md", chunk_size_tokens=50, overlap_tokens=10)
    assert len(chunks) == 3
    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert all(c.text.strip() for c in chunks)

    # Verify 10-token overlap between chunk 0 and chunk 1
    c0_tail = chunks[0].text.split()[-10:]
    c1_head = chunks[1].text.split()[:10]
    assert c0_tail == c1_head
