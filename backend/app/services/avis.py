from app.core.exceptions import AccesRefuse, ConflitMetier, RessourceIntrouvable
from app.models.avis import Avis
from app.repositories.avis import AvisRepository
from app.repositories.reservation import ReservationRepository


class AvisService:
    """Règles métier des avis. Ne connaît ni HTTP ni SQL."""

    def __init__(self, avis: AvisRepository, reservations: ReservationRepository) -> None:
        self.avis = avis
        self.reservations = reservations

    def laisser_avis(
        self, reservation_id: int, *, note: int, commentaire: str | None, current_user_id: int
    ) -> Avis:
        # Ordre des vérifications : on ne révèle pas l'état d'une
        # réservation à quelqu'un qui n'a pas le droit d'y toucher.
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        if reservation.borrower_id != current_user_id:
            raise AccesRefuse("Seul l'emprunteur peut laisser un avis sur ce prêt")
        if reservation.statut != "terminee":
            raise ConflitMetier("On ne peut noter qu'un prêt terminé")
        if self.avis.get_by_reservation(reservation_id) is not None:
            raise ConflitMetier("Vous avez déjà laissé un avis sur ce prêt")
        # La base garantit aussi l'unicité (uq_avis_reservation_id) et les bornes (ck_avis_note)
        return self.avis.add(
            Avis(reservation_id=reservation_id, note=note, commentaire=commentaire or None)
        )
