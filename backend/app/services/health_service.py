from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def check_database(db: Session) -> str:
    """Return "ok" if the database answers, otherwise "unreachable"."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return "unreachable"
    return "ok"
