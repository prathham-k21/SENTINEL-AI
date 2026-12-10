"""Security helpers for untrusted uploads, filenames, and AI prompt boundaries."""

from pathlib import Path
import re
import uuid

from app.core.exceptions import FileValidationError

_SAFE_CHAR_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_original_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from a user-supplied filename."""
    base_name = Path(filename or "").name.strip()
    if not base_name or base_name in {".", ".."}:
        raise FileValidationError("Uploaded filename is empty or invalid.")
    sanitized = _SAFE_CHAR_PATTERN.sub("_", base_name)
    return sanitized[:255]


def generate_internal_filename(extension: str) -> str:
    """Generate a non-predictable internal UUID filename preserving a validated extension."""
    ext = extension.lower() if extension.startswith(".") else f".{extension.lower()}"
    return f"{uuid.uuid4().hex}{ext}"


def resolve_safe_upload_path(upload_root: Path, internal_filename: str) -> Path:
    """Resolve an internal filename inside upload_root and prevent path traversal."""
    root_resolved = upload_root.resolve()
    candidate = (root_resolved / internal_filename).resolve()
    try:
        candidate.relative_to(root_resolved)
    except ValueError as exc:
        raise FileValidationError("Resolved file path escapes the upload directory.") from exc
    return candidate


def wrap_untrusted_text(content: str, label: str = "UNTRUSTED_DATA") -> str:
    """Delimit untrusted log or document content before inserting into LLM prompts."""
    safe_label = re.sub(r"[^A-Z0-9_]", "_", label.upper())
    return f"<{safe_label}>\n{content}\n</{safe_label}>"
