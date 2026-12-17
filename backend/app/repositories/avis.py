from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.avis import Avis


class AvisRepository:
    """Accès aux données des avis. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_reservation(self, reservation_id: int) -> Avis | None:
        return self.db.scalars(select(Avis).where(Avis.reservation_id == reservation_id)).first()

    def add(self, avis: Avis) -> Avis:
        self.db.add(avis)
        self.db.flush()
        self.db.refresh(avis)
        return avis
