
import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.logging import get_logger


logger = get_logger(__name__)


class AppError(Exception):
    """
    Base application exception.

    All expected application errors inherit from this class.
    """

    def __init__(
        self,
        code: str,
        message: str,
        http_status: int,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)

        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or {}


class ValidationFailed(AppError):

    def __init__(
        self,
        message: str = "Validation failed",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="VALIDATION_FAILED",
            message=message,
            http_status=422,
            details=details,
        )


class NotFound(AppError):

    def __init__(
        self,
        message: str = "Resource not found",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="NOT_FOUND",
            message=message,
            http_status=404,
            details=details,
        )


class Conflict(AppError):

    def __init__(
        self,
        message: str = "Resource conflict",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="CONFLICT",
            message=message,
            http_status=409,
            details=details,
        )


class PolicyBlocked(AppError):

    def __init__(
        self,
        message: str = "Operation blocked by policy",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="POLICY_BLOCKED",
            message=message,
            http_status=409,
            details=details,
        )


class SourceIntegrityError(AppError):

    def __init__(
        self,
        message: str = "Source integrity validation failed",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="SOURCE_INTEGRITY_ERROR",
            message=message,
            http_status=422,
            details=details,
        )


class ExtractionError(AppError):

    def __init__(
        self,
        message: str = "Document extraction failed",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="EXTRACTION_ERROR",
            message=message,
            http_status=502,
            details=details,
        )


class AccessDenied(AppError):

    def __init__(
        self,
        message: str = "Access denied",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="ACCESS_DENIED",
            message=message,
            http_status=403,
            details=details,
        )


class ImmutableViolation(AppError):

    def __init__(
        self,
        message: str = "Immutable resource cannot be modified",
        details: dict[str, Any] | None = None,
    ):
        super().__init__(
            code="IMMUTABLE_VIOLATION",
            message=message,
            http_status=409,
            details=details,
        )


def register_exception_handlers(app: FastAPI) -> None:
    """
    Register application-wide exception handlers.
    """

    @app.exception_handler(AppError)
    async def app_error_handler(
        request: Request,
        exc: AppError,
    ):
        request_id = getattr(
            request.state,
            "request_id",
            None,
        )

        return JSONResponse(
            status_code=exc.http_status,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "request_id": request_id,
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(
        request: Request,
        exc: Exception,
    ):
        request_id = getattr(
            request.state,
            "request_id",
            None,
        )

        # Do not log exception text or traceback because they
        # may contain confidential information.
        logger.error(
            "Unhandled application exception",
            extra={
                "error_type": type(exc).__name__,
            },
        )

        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected internal error occurred",
                "details": {},
                "request_id": request_id,
            },
        )


class InvalidNumber(ValueError):
    """Raised when a string cannot be parsed as a valid number."""


class PlaceholderValue(ValueError):
    """Raised when an RHP placeholder is used where a number is expected."""


class UnknownUnit(ValueError):
    """Raised when a unit is not supported by the unit catalogue."""


class IncompatibleUnits(ValueError):
    """Raised when two units cannot be converted into each other."""


class UnparseablePeriod(ValueError):
    """Raised when a financial period label cannot be interpreted."""


class InterimNotAnnualised(ValueError):
    """Raised when an interim financial period is annualised."""

class CatalogueError(ValueError):
    """Raised when formula catalogue validation fails."""


class UnsafeExpression(CatalogueError):
    """Raised when a formula contains unsupported syntax."""


class UnknownFormulaError(NotFound, CatalogueError):
    """Raised when a requested formula_id does not exist in the catalogue."""


class PolicyError(ValueError):
    """Raised when policy configuration loading or validation fails."""