
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


@pytest.fixture
def alembic_config(tmp_path):
    database_path = tmp_path / "test_migrations.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    project_root = Path(__file__).resolve().parents[2]

    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option(
        "script_location",
        str(project_root / "alembic"),
    )
    config.set_main_option("sqlalchemy.url", database_url)

    return config, database_url


def test_1_9_T1_upgrade_head_succeeds(alembic_config):
    config, database_url = alembic_config

    command.upgrade(config, "head")

    engine = create_engine(database_url)

    try:
        inspector = inspect(engine)
        assert "alembic_version" in inspector.get_table_names()
    finally:
        engine.dispose()


def test_1_9_T2_downgrade_and_upgrade_repeatable(alembic_config):
    config, database_url = alembic_config

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    engine = create_engine(database_url)

    try:
        inspector = inspect(engine)
        assert "alembic_version" in inspector.get_table_names()
    finally:
        engine.dispose()
