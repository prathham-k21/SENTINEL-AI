"""Text extraction, SHA-256 hashing, and token-window chunking for knowledge documents."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
from uuid import UUID

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.exceptions import FileValidationError


@dataclass(frozen=True)
class DocumentChunk:
    """Normalized text chunk carrying source document identity and ordinal index."""

    document_id: UUID
    chunk_index: int
    filename: str
    document_type: str
    text: str


def compute_sha256(file_path: Path) -> str:
    """Compute hex SHA-256 digest of a file using bounded reads."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def extract_text(file_path: Path, document_type: str) -> str:
    """Extract readable UTF-8 text from .txt, .md, or .pdf documents."""
    doc_type = document_type.lower().lstrip(".")
    if doc_type in {"txt", "md"}:
        raw_text = file_path.read_text(encoding="utf-8", errors="replace")
    elif doc_type == "pdf":
        try:
            reader = PdfReader(str(file_path))
            pages = [page.extract_text() or "" for page in reader.pages]
            raw_text = "\n\n".join(part.strip() for part in pages if part.strip())
        except (PdfReadError, OSError, ValueError) as exc:
            raise FileValidationError(
                f"Failed to read PDF document: {type(exc).__name__}"
            ) from exc
    else:
        raise FileValidationError(f"Unsupported knowledge document type '.{doc_type}'.")

    cleaned = raw_text.strip()
    if not cleaned:
        raise FileValidationError("Uploaded document contains no extractable text.")
    return cleaned


def chunk_text(
    text: str,
    document_id: UUID,
    filename: str,
    document_type: str,
    chunk_size_tokens: int = 500,
    overlap_tokens: int = 75,
) -> list[DocumentChunk]:
    """Split text into overlapping token windows without creating empty or redundant chunks."""
    cleaned = text.strip()
    if not cleaned:
        return []

    if chunk_size_tokens <= 0:
        raise ValueError("chunk_size_tokens must be positive.")
    if overlap_tokens < 0 or overlap_tokens >= chunk_size_tokens:
        raise ValueError("overlap_tokens must be >= 0 and < chunk_size_tokens.")

    tokens = cleaned.split()
    if len(tokens) <= chunk_size_tokens:
        return [
            DocumentChunk(
                document_id=document_id,
                chunk_index=0,
                filename=filename,
                document_type=document_type,
                text=cleaned,
            )
        ]

    step = chunk_size_tokens - overlap_tokens
    chunks: list[DocumentChunk] = []
    start = 0
    idx = 0

    while start < len(tokens):
        end = min(start + chunk_size_tokens, len(tokens))
        chunk_body = " ".join(tokens[start:end]).strip()
        if chunk_body:
            chunks.append(
                DocumentChunk(
                    document_id=document_id,
                    chunk_index=idx,
                    filename=filename,
                    document_type=document_type,
                    text=chunk_body,
                )
            )
            idx += 1
        if end >= len(tokens):
            break
        start += step

    return chunks
