
import pytest
from unittest.mock import MagicMock

import app.database as database


def test_1_2_T1_normal_request_commits_and_closes(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(
        database,
        "SessionLocal",
        lambda: session
    )

    generator = database.get_db()

    yielded_session = next(generator)

    assert yielded_session is session

    with pytest.raises(StopIteration):
        next(generator)

    session.commit.assert_called_once()
    session.rollback.assert_not_called()
    session.close.assert_called_once()


def test_1_2_T2_exception_rolls_back_and_closes(monkeypatch):
    session = MagicMock()
    monkeypatch.setattr(
        database,
        "SessionLocal",
        lambda: session
    )

    generator = database.get_db()

    yielded_session = next(generator)

    assert yielded_session is session

    with pytest.raises(RuntimeError, match="Test failure"):
        generator.throw(RuntimeError("Test failure"))

    session.rollback.assert_called_once()
    session.commit.assert_not_called()
    session.close.assert_called_once()



from unittest.mock import MagicMock
import app.database as database


def test_1_3_T1_database_available(monkeypatch):
    connection = MagicMock()
    context_manager = MagicMock()
    context_manager.__enter__.return_value = connection
    context_manager.__exit__.return_value = False

    engine = MagicMock()
    engine.connect.return_value = context_manager

    monkeypatch.setattr(database, "engine", engine)

    result = database.check_database_connection()

    assert result is True
    connection.execute.assert_called_once()


def test_1_3_T2_database_unavailable(monkeypatch):
    engine = MagicMock()
    engine.connect.side_effect = Exception("Connection refused")

    monkeypatch.setattr(database, "engine", engine)

    result = database.check_database_connection()

    assert result is False
