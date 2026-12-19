from dataclasses import dataclass
from datetime import date

from app.core.exceptions import RessourceIntrouvable
from app.core.horloge import date_a_paris
from app.models.avis import Avis
from app.repositories.avis import AvisRepository
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.services.regles_reservation import verifier_avis


@dataclass(frozen=True)
class AvisPublic:
    """Un avis vu par tout le monde : sans auteur ni réservation."""

    note: int
    commentaire: str | None
    date_avis: date


class AvisService:
    """Règles métier des avis. Ne connaît ni HTTP ni SQL."""

    def __init__(
        self, avis: AvisRepository, reservations: ReservationRepository, items: ItemRepository
    ) -> None:
        self.avis = avis
        self.reservations = reservations
        self.items = items

    def lister_publics(self, item_id: int) -> list[AvisPublic]:
        if self.items.get(item_id) is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        return [
            AvisPublic(note=a.note, commentaire=a.commentaire, date_avis=date_a_paris(a.created_at))
            for a in self.avis.list_by_item(item_id)
        ]

    def laisser_avis(
        self, reservation_id: int, *, note: int, commentaire: str | None, current_user_id: int
    ) -> Avis:
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        verifier_avis(reservation, current_user_id, self.avis.get_by_reservation(reservation_id))
        # La base garantit aussi l'unicité (uq_avis_reservation_id) et les bornes (ck_avis_note)
        return self.avis.add(
            Avis(reservation_id=reservation_id, note=note, commentaire=commentaire or None)
        )
