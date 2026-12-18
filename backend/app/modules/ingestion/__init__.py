"""Document ingestion and snapshot intake (Unit 6)."""

from app.modules.ingestion.service import (
    DocumentKind,
    IngestionResult,
    detect_document_kind,
    register_document,
)
from app.modules.ingestion.snapshots import (
    is_stale,
    market_data_age,
    register_snapshot,
)
from app.modules.ingestion.storage import FileStorage
from app.modules.ingestion.validators import (
    ScanStatus,
    ValidatedUpload,
    validate_upload,
)

__all__ = [
    "DocumentKind",
    "FileStorage",
    "IngestionResult",
    "ScanStatus",
    "ValidatedUpload",
    "detect_document_kind",
    "is_stale",
    "market_data_age",
    "register_document",
    "register_snapshot",
    "validate_upload",
]
