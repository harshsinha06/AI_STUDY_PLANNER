from sqlalchemy import text

from db.base import Base
from db.session import engine
from models import orm  # noqa: F401  Ensures ORM models are registered.


def _ensure_backward_compatible_user_schema() -> None:
    """
    Lightweight runtime migration for local SQLite compatibility.
    Adds missing auth columns if the users table was created in older versions.
    """
    with engine.begin() as connection:
        result = connection.execute(text("PRAGMA table_info(users)"))
        columns = {row[1] for row in result}
        if "hashed_password" not in columns:
            connection.execute(
                text("ALTER TABLE users ADD COLUMN hashed_password VARCHAR(255) DEFAULT ''")
            )
        if "whatsapp_number" not in columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN whatsapp_number VARCHAR(32)"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_backward_compatible_user_schema()
