"""Domain exceptions and FastAPI exception handlers."""

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import jsonlogger  # noqa: F401
import logging

logger = logging.getLogger(__name__)


class SentinelBaseError(Exception):
    """Base application exception mapped to a consistent JSON error payload."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class NotImplementedMilestoneError(SentinelBaseError):
    """Raised by contracted API routes scheduled for a future milestone."""

    def __init__(self, feature: str, milestone: str) -> None:
        super().__init__(
            message=f"{feature} is not implemented in Milestone 1 and is scheduled for {milestone}.",
            code="NOT_IMPLEMENTED",
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            details={"feature": feature, "planned_milestone": milestone},
        )


class ResourceNotFoundError(SentinelBaseError):
    """Raised when a requested entity does not exist."""

    def __init__(self, resource: str, identifier: str) -> None:
        super().__init__(
            message=f"{resource} '{identifier}' was not found.",
            code="NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
            details={"resource": resource, "identifier": identifier},
        )


class FileValidationError(SentinelBaseError):
    """Raised when an uploaded file fails extension, size, or path checks."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            code="INVALID_FILE",
            status_code=status.HTTP_400_BAD_REQUEST,
            details=details or {},
        )


class DuplicateDocumentError(SentinelBaseError):
    """Raised when a knowledge document with the same content hash already exists."""

    def __init__(self, content_hash: str, existing_id: str) -> None:
        super().__init__(
            message="A knowledge document with identical content has already been ingested.",
            code="DUPLICATE_DOCUMENT",
            status_code=status.HTTP_409_CONFLICT,
            details={"content_hash": content_hash, "existing_document_id": existing_id},
        )


class ConflictStateError(SentinelBaseError):
    """Raised when a state transition or export preconditions are violated."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message=message,
            code=code,
            status_code=status.HTTP_409_CONFLICT,
            details=details or {},
        )


class ExternalServiceError(SentinelBaseError):
    """Raised when embedding generation or Qdrant vector indexing fails."""

    def __init__(self, service: str, message: str) -> None:
        super().__init__(
            message=message,
            code="EXTERNAL_SERVICE_ERROR",
            status_code=status.HTTP_502_BAD_GATEWAY,
            details={"service": service},
        )


def _error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers on the FastAPI application."""

    @app.exception_handler(SentinelBaseError)
    async def handle_sentinel_error(_request: Request, exc: SentinelBaseError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_error_payload(
                "VALIDATION_ERROR",
                "Request validation failed.",
                jsonable_encoder(exc.errors()),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled application error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "INTERNAL_SERVER_ERROR",
                "An unexpected internal error occurred.",
            ),
        )
