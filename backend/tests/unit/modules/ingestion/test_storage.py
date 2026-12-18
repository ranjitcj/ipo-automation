"""Unit tests for 6.2 FileStorage."""

import hashlib

import pytest

from app.core.exceptions import ImmutableViolation, ValidationFailed
from app.modules.ingestion.storage import FileStorage
from tests.fixtures.ingestion_files import text_pdf_bytes


def test_6_2_t1_save_returns_path_and_file_exists(tmp_path):
    storage = FileStorage(tmp_path)
    payload = text_pdf_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    path = storage.save(_stream(payload), "case-1", digest, "tonbo_rhp.pdf")
    assert path.is_file()
    assert path.parent.name == digest[:2]
    assert path.name == f"{digest}_tonbo_rhp.pdf"
    assert storage.exists(path)


def test_6_2_t2_path_traversal_name_rejected(tmp_path):
    storage = FileStorage(tmp_path)
    payload = b"not-written"
    digest = hashlib.sha256(payload).hexdigest()
    with pytest.raises(ValidationFailed):
        storage.save(_stream(payload), "case-1", digest, "../../etc/passwd")
    assert list(tmp_path.rglob("passwd")) == []
    assert not any(path.is_file() for path in tmp_path.rglob("*"))


def test_6_2_t3_saving_same_path_twice_raises(tmp_path):
    storage = FileStorage(tmp_path)
    payload = text_pdf_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    storage.save(_stream(payload), "case-1", digest, "tonbo_rhp.pdf")
    with pytest.raises(ImmutableViolation):
        storage.save(_stream(payload), "case-1", digest, "tonbo_rhp.pdf")


def test_6_2_t4_open_returns_identical_bytes(tmp_path):
    storage = FileStorage(tmp_path)
    payload = text_pdf_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    path = storage.save(_stream(payload), "case-1", digest, "tonbo_rhp.pdf")
    with storage.open(path) as handle:
        assert handle.read() == payload


class _Stream:
    def __init__(self, data: bytes):
        self._data = data
        self._offset = 0

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            size = len(self._data) - self._offset
        chunk = self._data[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk

    def seek(self, offset: int, whence: int = 0) -> int:
        if whence != 0:
            raise OSError("only absolute seek")
        self._offset = offset
        return self._offset


def _stream(data: bytes) -> _Stream:
    return _Stream(data)
