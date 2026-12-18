"""Ingestion orchestration: checksum, versioning, storage, and document kind (Unit 6.3, 6.6)."""

from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.exceptions import ExtractionError, ValidationFailed
from app.db.models.document import DocumentModel
from app.db.repositories.audit_repo import AuditRepository
from app.db.repositories.document_repo import DocumentRepository
from app.modules.ingestion.storage import FileStorage
from app.modules.ingestion.validators import (
    Scanner,
    UploadLike,
    validate_upload,
)


class DocumentKind(str, Enum):
    PDF_TEXT = "pdf_text"
    PDF_SCANNED = "pdf_scanned"
    XLSX = "xlsx"
    DOCX = "docx"
    PPTX = "pptx"
    CSV = "csv"
    IMAGE = "image"
    UNREADABLE = "unreadable"


_IMAGE_EXTENSIONS = frozenset({"png", "jpg", "jpeg"})
_KIND_BY_EXTENSION = {
    "xlsx": DocumentKind.XLSX,
    "docx": DocumentKind.DOCX,
    "pptx": DocumentKind.PPTX,
    "csv": DocumentKind.CSV,
}


@dataclass(frozen=True)
class IngestionResult:
    document: DocumentModel
    duplicate: bool


def register_document(
    session: Session,
    case_id: str,
    upload: UploadLike | Any,
    metadata: dict[str, Any],
    actor: str,
    *,
    storage: FileStorage | None = None,
    scanner: Scanner | None = None,
    retrieved_at: datetime | None = None,
    source_label: str | None = None,
    source_url_text: str | None = None,
    document_repository: DocumentRepository | None = None,
    audit_repository: AuditRepository | None = None,
) -> IngestionResult:
    """Validate, fingerprint, store, and record one immutable document version."""
    if not actor or not str(actor).strip():
        raise ValidationFailed(
            message="Upload validation failed",
            details={"errors": [{"field": "actor", "message": "actor is required"}]},
        )

    validated = validate_upload(upload, metadata, scanner=scanner)
    file_storage = storage or _default_storage()
    documents = document_repository or DocumentRepository(session)
    audit = audit_repository or AuditRepository(session)

    temp_path = _stream_to_temp(upload)
    pending_delete: Path | None = None
    try:
        digest = _sha256_file(temp_path)
        existing = documents.get_by_checksum(case_id, digest)
        if existing is not None:
            return IngestionResult(document=existing, duplicate=True)

        prior = documents.get_latest_by_type_and_name(
            case_id, validated.doc_type, validated.file_name
        )
        if prior is None:
            document_uid = str(uuid4())
            version_no = 1
        else:
            document_uid = prior.document_uid
            version_no = prior.version_no + 1

        with temp_path.open("rb") as stream:
            stored = file_storage.save(stream, case_id, digest, validated.file_name)
        pending_delete = stored

        probe = _KindProbe(storage_path=str(stored), file_name=validated.file_name)
        kind = detect_document_kind(probe)
        ingested_at = utc_now()
        document = documents.add(
            case_id=case_id,
            document_uid=document_uid,
            version_no=version_no,
            file_name=validated.file_name,
            doc_type=validated.doc_type,
            version_date=validated.version_date,
            source_owner=validated.source_owner,
            confidentiality=validated.confidentiality,
            license_restricted=validated.license_restricted,
            reference_only=validated.reference_only,
            sha256=digest,
            size=validated.size,
            storage_path=str(stored),
            scan_status=validated.scan_status,
            document_kind=kind.value,
            ingested_at=ingested_at,
            retrieved_at=retrieved_at,
            source_label=source_label,
            source_url_text=source_url_text,
        )
        audit.append(
            case_id=case_id,
            actor=actor,
            action="DOCUMENT_INGESTED",
            entity="document",
            entity_id=document.id,
            after={
                "document_id": document.id,
                "document_uid": document.document_uid,
                "version_no": document.version_no,
                "file_name": document.file_name,
                "doc_type": document.doc_type,
                "sha256": document.sha256,
                "document_kind": document.document_kind,
                "scan_status": document.scan_status,
            },
            reason="Document ingested",
            version=version_no,
        )
        pending_delete = None
        return IngestionResult(document=document, duplicate=False)
    except Exception:
        if pending_delete is not None:
            file_storage.delete(pending_delete)
        raise
    finally:
        temp_path.unlink(missing_ok=True)


def detect_document_kind(document: Any) -> DocumentKind:
    """Classify a stored file. Corrupt PDFs raise ExtractionError and are flagged unreadable."""
    file_name = str(getattr(document, "file_name", "") or "")
    storage_path = getattr(document, "storage_path", None)
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""

    if extension in _KIND_BY_EXTENSION:
        return _KIND_BY_EXTENSION[extension]
    if extension in _IMAGE_EXTENSIONS:
        return DocumentKind.IMAGE
    if extension != "pdf":
        _flag_unreadable(document)
        raise ExtractionError(
            message="Document type cannot be classified",
            details={"unreadable": True, "file_name": file_name},
        )
    if not storage_path:
        _flag_unreadable(document)
        raise ExtractionError(
            message="Stored file path is missing",
            details={"unreadable": True, "file_name": file_name},
        )

    try:
        import pymupdf

        pdf = pymupdf.open(str(storage_path))
        try:
            if pdf.is_encrypted and not pdf.authenticate(""):
                raise ExtractionError(
                    message="PDF is encrypted",
                    details={"unreadable": True, "encrypted": True, "file_name": file_name},
                )
            if pdf.page_count < 1:
                raise ExtractionError(
                    message="PDF has no pages",
                    details={"unreadable": True, "file_name": file_name},
                )
            indexes = {0, pdf.page_count // 2, pdf.page_count - 1}
            for index in sorted(indexes):
                text = pdf[index].get_text("text") or ""
                if text.strip():
                    return DocumentKind.PDF_TEXT
            return DocumentKind.PDF_SCANNED
        finally:
            pdf.close()
    except ExtractionError:
        _flag_unreadable(document)
        raise
    except Exception as exc:
        _flag_unreadable(document)
        raise ExtractionError(
            message="PDF is unreadable",
            details={"unreadable": True, "file_name": file_name},
        ) from exc


class _KindProbe:
    def __init__(self, storage_path: str, file_name: str) -> None:
        self.storage_path = storage_path
        self.file_name = file_name
        self.document_kind: str | None = None


def _flag_unreadable(document: Any) -> None:
    if hasattr(document, "document_kind"):
        document.document_kind = DocumentKind.UNREADABLE.value


def _default_storage() -> FileStorage:
    from app.config import get_settings

    return FileStorage(get_settings().storage_root)


def _stream_to_temp(upload: UploadLike | Any) -> Path:
    stream = getattr(upload, "file", None)
    if stream is None or not hasattr(stream, "read"):
        stream = upload
    stream.seek(0)
    handle = tempfile.NamedTemporaryFile(delete=False)
    try:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
        handle.flush()
    finally:
        handle.close()
    return Path(handle.name)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
