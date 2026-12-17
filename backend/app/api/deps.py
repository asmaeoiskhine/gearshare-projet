from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """Une session par requête HTTP, et une transaction par requête.

    - tout s'est bien passé : commit ;
    - une exception a été levée (dans la route ou un service) : rollback,
      rien n'est écrit en base ;
    - dans tous les cas : la session est fermée.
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


DbSession = Annotated[Session, Depends(get_db)]
