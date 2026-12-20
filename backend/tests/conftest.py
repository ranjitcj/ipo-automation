"""Run PostgreSQL tests in a disposable database, separate from workspace cases."""
import os
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from app.config import Settings

_original = os.environ.get("DATABASE_URL")
_base = make_url(Settings().database_url)
_name = "uc2_pytest_" + uuid4().hex
_admin = None
_created = False
if _base.get_backend_name() != "postgresql":
    raise RuntimeError("Tests require a PostgreSQL URL for the isolated test database.")
os.environ["DATABASE_URL"] = _base.set(database=_name).render_as_string(hide_password=False)


def pytest_sessionstart(session):
    global _admin, _created
    if session.config.option.collectonly:
        return
    _admin = create_engine(_base.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with _admin.connect() as connection:
        connection.exec_driver_sql('CREATE DATABASE "' + _name + '"')
    _created = True


def pytest_unconfigure(config):
    global _created
    try:
        if _created:
            module = sys.modules.get("app.database")
            if module:
                module.engine.dispose()
            with _admin.connect() as connection:
                connection.exec_driver_sql('DROP DATABASE "' + _name + '" WITH (FORCE)')
            _created = False
    finally:
        if _admin:
            _admin.dispose()
        if _original is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = _original
