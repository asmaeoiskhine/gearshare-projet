from app.core.exceptions import RessourceIntrouvable
from app.models.avis import Avis
from app.repositories.avis import AvisRepository
from app.repositories.reservation import ReservationRepository
from app.services.regles_reservation import verifier_avis


class AvisService:
    """Règles métier des avis. Ne connaît ni HTTP ni SQL."""

    def __init__(self, avis: AvisRepository, reservations: ReservationRepository) -> None:
        self.avis = avis
        self.reservations = reservations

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
