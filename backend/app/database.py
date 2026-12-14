import logging
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

DB_CONNECT_TIMEOUT_SECONDS = 3
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator

from app.config import get_settings

settings = get_settings()

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_timeout=DB_CONNECT_TIMEOUT_SECONDS,
    connect_args={
        "connect_timeout": DB_CONNECT_TIMEOUT_SECONDS
    },
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def get_db() -> Generator[Session, None, None]:
    """
    Provides a database session for a request.

    Commits on successful completion.
    Rolls back on exceptions.
    Always closes the session.
    """
    db = SessionLocal()

    try:
        yield db
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def check_database_connection() -> bool:
    """
    Checks whether the database is accessible.

    Returns:
        True: Database connection successful.
        False: Database connection failed.

    Never propagates ordinary connection errors.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    except Exception:
        logger.exception(
            "Database connectivity check failed"
        )
        return False
