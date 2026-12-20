from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ConflitMetier
from app.models.avis import Avis
from app.models.item import Item
from app.models.reservation import Reservation


class AvisRepository:
    """Accès aux données des avis. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_reservation(self, reservation_id: int) -> Avis | None:
        return self.db.scalars(select(Avis).where(Avis.reservation_id == reservation_id)).first()

    def list_by_item(self, item_id: int) -> list[Avis]:
        """Tous les avis d'un item, les plus récents en premier."""
        stmt = (
            select(Avis)
            .join(Reservation, Reservation.id == Avis.reservation_id)
            .where(Reservation.item_id == item_id)
            .order_by(Avis.created_at.desc(), Avis.id.desc())
        )
        return list(self.db.scalars(stmt))

    def list_by_owner(self, owner_id: int) -> list[Avis]:
        """Avis publics sur les objets d'un propriétaire, du plus récent au plus ancien."""
        stmt = (
            select(Avis)
            .join(Reservation, Reservation.id == Avis.reservation_id)
            .join(Item, Item.id == Reservation.item_id)
            .options(selectinload(Avis.reservation).selectinload(Reservation.item))
            .where(Item.owner_id == owner_id)
            .order_by(Avis.created_at.desc(), Avis.id.desc())
        )
        return list(self.db.scalars(stmt))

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
