"""Upload validation utilities enforcing extension and size policies."""

from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.exceptions import FileValidationError
from app.core.security import generate_internal_filename, sanitize_original_filename

_UPLOAD_CHUNK_SIZE = 64 * 1024


@dataclass(frozen=True)
class ValidatedUpload:
    """Result of validating an incoming uploaded file."""

    original_filename: str
    internal_filename: str
    extension: str
    file_size: int


def validate_upload_metadata(
    filename: str | None,
    file_size: int,
    allowed_extensions: list[str],
    max_size_bytes: int,
) -> ValidatedUpload:
    """Validate uploaded filename extension and size, returning safe metadata."""
    if not filename:
        raise FileValidationError("A filename is required.")

    sanitized_name = sanitize_original_filename(filename)
    extension = Path(sanitized_name).suffix.lower()

    if not extension or extension not in allowed_extensions:
        raise FileValidationError(
            f"File extension '{extension or 'none'}' is not allowed.",
            details={"allowed_extensions": allowed_extensions},
        )

    if file_size <= 0:
        raise FileValidationError("Uploaded file must not be empty.")

    if file_size > max_size_bytes:
        raise FileValidationError(
            f"Uploaded file exceeds maximum allowed size of {max_size_bytes} bytes.",
            details={"file_size": file_size, "max_size_bytes": max_size_bytes},
        )

    return ValidatedUpload(
        original_filename=sanitized_name,
        internal_filename=generate_internal_filename(extension),
        extension=extension.lstrip("."),
        file_size=file_size,
    )


async def stream_upload_to_disk(
    upload: UploadFile, target_path: Path, max_size_bytes: int
) -> int:
    """Stream an UploadFile to disk in bounded chunks while enforcing size limits."""
    total_bytes = 0
    try:
        with target_path.open("wb") as out_file:
            while chunk := await upload.read(_UPLOAD_CHUNK_SIZE):
                total_bytes += len(chunk)
                if total_bytes > max_size_bytes:
                    raise FileValidationError(
                        f"Uploaded file exceeds maximum allowed size of {max_size_bytes} bytes.",
                        details={"max_size_bytes": max_size_bytes},
                    )
                out_file.write(chunk)
    except Exception:
        target_path.unlink(missing_ok=True)
        raise

    if total_bytes == 0:
        target_path.unlink(missing_ok=True)
        raise FileValidationError("Uploaded file must not be empty.")
    return total_bytes
