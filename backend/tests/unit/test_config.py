
import pytest
from decimal import Decimal
from pydantic import ValidationError

from app.config import Settings, get_settings


def test_1_1_T1_settings_build_and_types(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test"
    )
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    monkeypatch.setenv("DISPLAY_TOLERANCE", "0.01")

    get_settings.cache_clear()
    settings = get_settings()

    assert isinstance(settings, Settings)
    assert settings.display_tolerance == Decimal("0.01")
    assert settings.storage_root == tmp_path

    get_settings.cache_clear()


def test_1_1_T2_llm_enabled_without_key(tmp_path):
    with pytest.raises(ValidationError, match="llm_api_key"):
        Settings(
            database_url="postgresql+psycopg://test:test@localhost/test",
            storage_root=tmp_path,
            llm_enabled=True,
            llm_model="test-model",
        )


def test_1_1_T3_storage_not_writable(tmp_path, monkeypatch):
    import app.config as config_module

    monkeypatch.setattr(
        config_module.os,
        "access",
        lambda path, mode: False
    )

    with pytest.raises(
        ValidationError,
        match="storage_root is not writable"
    ):
        Settings(
            database_url="postgresql+psycopg://test:test@localhost/test",
            storage_root=tmp_path,
        )


def test_1_1_T4_settings_cached(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost/test"
    )
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))

    get_settings.cache_clear()

    first = get_settings()
    second = get_settings()

    assert first is second

    get_settings.cache_clear()
