"""Immutable local file storage for ingested documents (Unit 6.2)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO

from app.core.exceptions import AppError, ImmutableViolation, ValidationFailed


_SAFE_NAME = re.compile(r"[^A-Za-z0-9._-]+")
_HEX = re.compile(r"^[0-9a-f]{64}$")


class FileStorage:
    """Writes files under storage_root/<case_id>/<sha256_prefix>/<sha256>_<safe_name>."""

    def __init__(self, storage_root: str | Path) -> None:
        self.root = Path(storage_root)

    def save(self, stream: BinaryIO, case_id: str, sha256: str, name: str) -> Path:
        safe_case = self._safe_case_id(case_id)
        digest = self._digest(sha256)
        safe_name = self._safe_file_name(name)
        destination = self.root / safe_case / digest[:2] / f"{digest}_{safe_name}"
        self._assert_inside_root(destination)
        if destination.exists():
            raise ImmutableViolation(
                message="Stored file already exists and cannot be overwritten",
                details={"storage_path": str(destination)},
            )
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as handle:
                if hasattr(stream, "seek"):
                    stream.seek(0)
                while True:
                    chunk = stream.read(1024 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
        except FileExistsError as exc:
            raise ImmutableViolation(
                message="Stored file already exists and cannot be overwritten",
                details={"storage_path": str(destination)},
            ) from exc
        except OSError as exc:
            raise AppError(
                code="STORAGE_ERROR",
                message="Failed to write the uploaded file",
                http_status=500,
                details={"file_name": safe_name},
            ) from exc
        return destination

    def open(self, storage_path: str | Path) -> BinaryIO:
        path = self._resolve_existing(storage_path)
        try:
            return path.open("rb")
        except OSError as exc:
            raise AppError(
                code="STORAGE_ERROR",
                message="Failed to open the stored file",
                http_status=500,
                details={"storage_path": str(path)},
            ) from exc

    def exists(self, storage_path: str | Path) -> bool:
        try:
            path = self._resolve_existing(storage_path)
        except ValidationFailed:
            return False
        return path.is_file()

    def delete(self, storage_path: str | Path) -> None:
        """Remove an orphan file created when persistence fails after save."""
        path = Path(storage_path)
        resolved = path.resolve()
        self._assert_inside_root(resolved)
        try:
            if resolved.is_file():
                resolved.unlink()
        except OSError as exc:
            raise AppError(
                code="STORAGE_ERROR",
                message="Failed to remove an orphan stored file",
                http_status=500,
                details={"storage_path": str(resolved)},
            ) from exc

    def _safe_case_id(self, case_id: str) -> str:
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValidationFailed(
                message="Invalid storage case id",
                details={"errors": [{"field": "case_id", "message": "case_id is required"}]},
            )
        if _has_traversal(case_id) or any(sep in case_id for sep in ("/", "\\")):
            raise ValidationFailed(
                message="Path traversal attempt",
                details={"errors": [{"field": "case_id", "message": "case_id contains a path"}]},
            )
        cleaned = _SAFE_NAME.sub("_", case_id.strip())
        if not cleaned or cleaned in {".", ".."}:
            raise ValidationFailed(
                message="Invalid storage case id",
                details={"errors": [{"field": "case_id", "message": "case_id is not a safe path segment"}]},
            )
        return cleaned

    def _digest(self, sha256: str) -> str:
        digest = (sha256 or "").strip().lower()
        if not _HEX.match(digest):
            raise ValidationFailed(
                message="Invalid checksum",
                details={"errors": [{"field": "sha256", "message": "sha256 must be 64 hex characters"}]},
            )
        return digest

    def _safe_file_name(self, name: str) -> str:
        if not isinstance(name, str) or not name.strip() or _has_traversal(name):
            raise ValidationFailed(
                message="Path traversal attempt",
                details={"errors": [{"field": "file_name", "message": "File name is not safe to store"}]},
            )
        base = Path(name.replace("\\", "/")).name
        if base != name.strip() or base in {".", ".."}:
            raise ValidationFailed(
                message="Path traversal attempt",
                details={"errors": [{"field": "file_name", "message": "File name must not include a path"}]},
            )
        cleaned = _SAFE_NAME.sub("_", base).strip("._")
        if not cleaned:
            raise ValidationFailed(
                message="Path traversal attempt",
                details={"errors": [{"field": "file_name", "message": "File name is empty after sanitising"}]},
            )
        return cleaned

    def _resolve_existing(self, storage_path: str | Path) -> Path:
        path = Path(storage_path).resolve()
        self._assert_inside_root(path)
        return path

    def _assert_inside_root(self, path: Path) -> None:
        root = self.root.resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise ValidationFailed(
                message="Path traversal attempt",
                details={"errors": [{"field": "storage_path", "message": "Path escapes storage root"}]},
            ) from exc


def _has_traversal(value: str) -> bool:
    normalized = value.replace("\\", "/")
    if "\x00" in value:
        return True
    return any(part == ".." for part in normalized.split("/")) or normalized.startswith("/")
