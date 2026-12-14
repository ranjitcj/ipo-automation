
import hashlib
import json

from pathlib import Path
from typing import Any

from app.core.exceptions import NotFound


def sha256_file(path: str | Path) -> str:
    """
    Calculate SHA-256 hash of a file.

    Reads the file in 1 MB chunks to avoid loading
    large IPO documents entirely into memory.
    """

    file_path = Path(path)

    try:
        sha256 = hashlib.sha256()

        with file_path.open("rb") as file:
            for chunk in iter(
                lambda: file.read(1024 * 1024),
                b"",
            ):
                sha256.update(chunk)

        return sha256.hexdigest()

    except FileNotFoundError as exc:
        raise NotFound(
            message="Source file not found",
            details={"file_name": file_path.name},
        ) from exc


def sha256_text(text: str) -> str:
    """
    Calculate SHA-256 hash of UTF-8 text.
    """

    return hashlib.sha256(
        text.encode("utf-8")
    ).hexdigest()


def chain_hash(
    prev_hash: str,
    canonical_json: dict[str, Any] | str,
) -> str:
    """
    Generate a deterministic audit-chain hash.

    Dictionary keys are sorted and whitespace is removed
    before hashing.
    """

    if isinstance(canonical_json, dict):
        canonical = json.dumps(
            canonical_json,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
    elif isinstance(canonical_json, str):
        canonical = canonical_json
    else:
        raise TypeError(
            "canonical_json must be a dictionary or string"
        )

    payload = prev_hash + canonical

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()
