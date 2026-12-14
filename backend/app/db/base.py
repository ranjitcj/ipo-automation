
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    Base class for all SQLAlchemy database models.

    All future database models must inherit from this class.
    Alembic uses Base.metadata to detect schema changes.
    """
    pass
