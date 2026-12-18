"""Upload validation for document ingestion (Unit 6.1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, BinaryIO, Protocol

from app.core.enums import ConfidentialityLevel
from app.core.exceptions import ValidationFailed


class ScanStatus(str, Enum):
    CLEAN = "CLEAN"
    INFECTED = "INFECTED"
    NOT_SCANNED = "NOT_SCANNED"


class DocumentType(str, Enum):
    RHP = "RHP"
    ANCHOR_LETTER = "ANCHOR_LETTER"
    NSE_ISSUE_INFO = "NSE_ISSUE_INFO"
    NSE_POST_ANCHOR = "NSE_POST_ANCHOR"
    RATING_RATIONALE = "RATING_RATIONALE"
    PRICE_BAND_AD = "PRICE_BAND_AD"
    POLICY_EXTRACT = "POLICY_EXTRACT"
    EXPOSURE_SUMMARY = "EXPOSURE_SUMMARY"
    SNAPSHOT = "SNAPSHOT"
    TEMPLATE = "TEMPLATE"
    EXPECTED_WORKING = "EXPECTED_WORKING"
    PREVIOUS_NOTE = "PREVIOUS_NOTE"


ALLOWED_EXTENSIONS = frozenset({"pdf", "xlsx", "docx", "pptx", "png", "jpg", "jpeg", "csv"})

SOURCE_OWNERS = frozenset(
    {
        "issuer",
        "exchange",
        "internal policy owner",
        "approved public provider",
    }
)

REFERENCE_ONLY_TYPES = frozenset(
    {
        DocumentType.TEMPLATE.value,
        DocumentType.EXPECTED_WORKING.value,
        DocumentType.PREVIOUS_NOTE.value,
    }
)

_OFFICE_EXTENSIONS = frozenset({"xlsx", "docx", "pptx"})
_READ_CHUNK = 1024 * 1024


class UploadLike(Protocol):
    filename: str | None

    def read(self, size: int = -1) -> bytes: ...

    def seek(self, offset: int, whence: int = 0) -> int: ...


class Scanner(Protocol):
    def __call__(self, content: bytes) -> ScanStatus | str: ...


@dataclass(frozen=True)
class ValidatedUpload:
    file_name: str
    extension: str
    size: int
    scan_status: str
    doc_type: str
    confidentiality: str
    version_date: date
    source_owner: str
    license_restricted: bool
    reference_only: bool


def default_scanner(_content: bytes) -> ScanStatus:
    """Virus scanning is deferred. Record that the file was not scanned."""
    return ScanStatus.NOT_SCANNED


def validate_upload(
    file: UploadLike | Any,
    metadata: dict[str, Any],
    *,
    scanner: Scanner | None = None,
    max_bytes: int | None = None,
) -> ValidatedUpload:
    """Validate extension, magic bytes, size, scan status, and metadata.

    Every problem is collected and returned together on ValidationFailed.
    """
    errors: list[dict[str, str]] = []
    stream = _stream_of(file)
    file_name = _file_name_of(file)
    extension = _extension_of(file_name, errors)
    limit = _max_bytes(max_bytes)

    content = _read_limited(stream, limit, errors)
    if extension and content is not None and not _matches_magic(extension, content):
        errors.append(
            {
                "field": "file",
                "message": f"File content does not match the .{extension} extension",
            }
        )

    scan_status = ScanStatus.NOT_SCANNED
    if content is not None and not any(item["field"] == "file" and "limit" in item["message"] for item in errors):
        scan_status = _run_scanner(scanner or default_scanner, content, errors)

    doc_type = _document_type(metadata, errors)
    confidentiality = _confidentiality(metadata, errors)
    version_date = _version_date(metadata, errors)
    source_owner = _source_owner(metadata, errors)
    license_restricted = _license_restricted(metadata, doc_type, errors)
    reference_only = _reference_only(metadata, doc_type)

    if errors or version_date is None or not extension or not doc_type or not confidentiality or not source_owner:
        raise ValidationFailed(
            message="Upload validation failed",
            details={"errors": errors},
        )

    return ValidatedUpload(
        file_name=file_name,
        extension=extension,
        size=len(content or b""),
        scan_status=scan_status.value if isinstance(scan_status, ScanStatus) else str(scan_status),
        doc_type=doc_type,
        confidentiality=confidentiality,
        version_date=version_date,
        source_owner=source_owner,
        license_restricted=license_restricted,
        reference_only=reference_only,
    )


def _stream_of(file: UploadLike | Any) -> BinaryIO:
    inner = getattr(file, "file", None)
    if inner is not None and hasattr(inner, "read"):
        return inner
    if hasattr(file, "read"):
        return file
    raise ValidationFailed(
        message="Upload validation failed",
        details={"errors": [{"field": "file", "message": "Upload is not readable"}]},
    )


def _file_name_of(file: UploadLike | Any) -> str:
    name = getattr(file, "filename", None)
    if not isinstance(name, str) or not name.strip():
        return ""
    return name.strip()


def _extension_of(file_name: str, errors: list[dict[str, str]]) -> str:
    if not file_name or "/" in file_name or "\\" in file_name or _has_dot_segment(file_name):
        errors.append(
            {
                "field": "file_name",
                "message": "File name is missing or contains a path",
            }
        )
        return ""
    suffix = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if suffix not in ALLOWED_EXTENSIONS:
        errors.append(
            {
                "field": "file_name",
                "message": f"Extension .{suffix or '(none)'} is not allowed",
            }
        )
        return ""
    return suffix


def _has_dot_segment(file_name: str) -> bool:
    normalized = file_name.replace("\\", "/")
    return any(part == ".." for part in normalized.split("/"))


def _max_bytes(max_bytes: int | None) -> int:
    if max_bytes is not None:
        return max_bytes
    from app.config import get_settings

    return int(get_settings().max_upload_mb) * 1024 * 1024


def _read_limited(stream: BinaryIO, limit: int, errors: list[dict[str, str]]) -> bytes | None:
    try:
        stream.seek(0)
    except (OSError, AttributeError) as exc:
        errors.append({"field": "file", "message": "Upload stream must be seekable"})
        raise ValidationFailed(
            message="Upload validation failed",
            details={"errors": errors},
        ) from exc

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(_READ_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            errors.append(
                {
                    "field": "file",
                    "message": f"File exceeds the upload limit of {limit} bytes",
                }
            )
            stream.seek(0)
            return None
        chunks.append(chunk)
    stream.seek(0)
    content = b"".join(chunks)
    if not content:
        errors.append({"field": "file", "message": "File is empty"})
        return None
    return content


def _matches_magic(extension: str, content: bytes) -> bool:
    if extension == "pdf":
        return content.startswith(b"%PDF")
    if extension == "png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {"jpg", "jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if extension in _OFFICE_EXTENSIONS:
        return content.startswith(b"PK\x03\x04")
    if extension == "csv":
        if content.startswith((b"%PDF", b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"PK\x03\x04")):
            return False
        sample = content[:8192]
        return b"\x00" not in sample
    return False


def _run_scanner(
    scanner: Scanner,
    content: bytes,
    errors: list[dict[str, str]],
) -> ScanStatus:
    try:
        raw = scanner(content)
        status = ScanStatus(raw)
    except ValidationFailed:
        raise
    except (ValueError, TypeError) as exc:
        errors.append({"field": "scan_status", "message": "Virus scanner returned an unknown status"})
        return ScanStatus.NOT_SCANNED
    except Exception as exc:
        errors.append({"field": "scan_status", "message": "Virus scan failed"})
        return ScanStatus.NOT_SCANNED

    if status is ScanStatus.INFECTED:
        errors.append({"field": "scan_status", "message": "Virus scan reported INFECTED"})
    return status


def _document_type(metadata: dict[str, Any], errors: list[dict[str, str]]) -> str:
    raw = metadata.get("document_type")
    if raw is None or str(raw).strip() == "":
        errors.append({"field": "document_type", "message": "document_type is required"})
        return ""
    try:
        return DocumentType(str(raw)).value
    except ValueError:
        errors.append(
            {
                "field": "document_type",
                "message": f"document_type {raw!r} is not an allowed type",
            }
        )
        return ""


def _confidentiality(metadata: dict[str, Any], errors: list[dict[str, str]]) -> str:
    raw = metadata.get("confidentiality")
    if raw is None or str(raw).strip() == "":
        errors.append({"field": "confidentiality", "message": "confidentiality is required"})
        return ""
    try:
        return ConfidentialityLevel(str(raw)).value
    except ValueError:
        errors.append(
            {
                "field": "confidentiality",
                "message": "confidentiality must be PUBLIC, INTERNAL, CONFIDENTIAL, or RESTRICTED",
            }
        )
        return ""


def _version_date(metadata: dict[str, Any], errors: list[dict[str, str]]) -> date | None:
    raw = metadata.get("version_date", None)
    if raw is None or raw == "":
        errors.append({"field": "version_date", "message": "version_date is required"})
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            errors.append({"field": "version_date", "message": "version_date must be an ISO date"})
            return None
    errors.append({"field": "version_date", "message": "version_date must be a date"})
    return None


def _source_owner(metadata: dict[str, Any], errors: list[dict[str, str]]) -> str:
    raw = metadata.get("source_owner")
    if raw is None or str(raw).strip() == "":
        errors.append({"field": "source_owner", "message": "source_owner is required"})
        return ""
    owner = str(raw).strip()
    if owner not in SOURCE_OWNERS:
        errors.append(
            {
                "field": "source_owner",
                "message": "source_owner is not in the controlled list",
            }
        )
        return ""
    return owner


def _license_restricted(
    metadata: dict[str, Any],
    doc_type: str,
    errors: list[dict[str, str]],
) -> bool:
    raw = metadata.get("license_restricted", False)
    flag = bool(raw)
    if doc_type == DocumentType.RATING_RATIONALE.value and not flag:
        errors.append(
            {
                "field": "license_restricted",
                "message": "Rating rationale must set license_restricted=true",
            }
        )
    return flag


def _reference_only(metadata: dict[str, Any], doc_type: str) -> bool:
    if doc_type in REFERENCE_ONLY_TYPES:
        return True
    return bool(metadata.get("reference_only", False))
