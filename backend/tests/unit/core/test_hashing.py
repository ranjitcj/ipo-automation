
import hashlib

import pytest

from app.core.hashing import (
    sha256_file,
    sha256_text,
    chain_hash,
)

from app.core.exceptions import NotFound


def test_1_7_T1_known_string_hash():

    result = sha256_text("abc")

    expected = (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )

    assert result == expected


def test_1_7_T2_large_file_hash(tmp_path):

    file_path = tmp_path / "large_test_file.bin"

    content = b"A" * (5 * 1024 * 1024)

    file_path.write_bytes(content)

    result = sha256_file(file_path)

    expected = hashlib.sha256(content).hexdigest()

    assert result == expected


def test_1_7_T3_missing_file():

    with pytest.raises(
        NotFound,
        match="Source file not found",
    ):
        sha256_file("missing_document.pdf")


def test_1_7_T4_chain_hash_key_order_independent():

    previous_hash = "abc123"

    data_one = {
        "case_id": "CASE-001",
        "action": "DOCUMENT_UPLOADED",
        "document_id": "DOC-001",
    }

    data_two = {
        "document_id": "DOC-001",
        "action": "DOCUMENT_UPLOADED",
        "case_id": "CASE-001",
    }

    hash_one = chain_hash(previous_hash, data_one)
    hash_two = chain_hash(previous_hash, data_two)

    assert hash_one == hash_two
    assert len(hash_one) == 64
