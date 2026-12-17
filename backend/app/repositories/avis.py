from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflitMetier
from app.models.avis import Avis


class AvisRepository:
    """Accès aux données des avis. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_reservation(self, reservation_id: int) -> Avis | None:
        return self.db.scalars(select(Avis).where(Avis.reservation_id == reservation_id)).first()

    def add(self, avis: Avis) -> Avis:
        # Savepoint : si la base refuse l'insertion (deux envois simultanés qui passent
        # tous les deux la vérification du service), on n'annule que cette insertion.
        try:
            with self.db.begin_nested():
                self.db.add(avis)
                self.db.flush()
        except IntegrityError as exc:
            if "uq_avis_reservation_id" in str(exc.orig):
                raise ConflitMetier("Vous avez déjà laissé un avis sur ce prêt") from exc
            raise
        self.db.refresh(avis)
        return avis
