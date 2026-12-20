from datetime import date

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AccesRefuse, ConflitMetier, RessourceIntrouvable
from app.models.reservation import Reservation
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository


class ReservationService:
    """Règles métier des réservations. Ne connaît ni HTTP ni SQL."""

    def __init__(self, reservations: ReservationRepository, items: ItemRepository) -> None:
        self.reservations = reservations
        self.items = items

    def get(self, reservation_id: int) -> Reservation:
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        return reservation

    def lister(self, *, item_id: int | None, skip: int, limit: int) -> list[Reservation]:
        return self.reservations.list_all(item_id=item_id, skip=skip, limit=limit)

    def creer(self, *, item_id: int, borrower_id: int, debut: date, fin: date) -> Reservation:
        item = self.items.get(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        if item.owner_id == borrower_id:
            raise ConflitMetier("Vous ne pouvez pas réserver votre propre matériel")
        if not item.disponible:
            raise ConflitMetier("Ce matériel n'est pas disponible")
        if self.reservations.find_chevauchements(item_id, debut, fin):
            raise ConflitMetier("Ce créneau est déjà réservé")
        try:
            return self.reservations.add(
                Reservation(
                    item_id=item_id,
                    borrower_id=borrower_id,
                    date_debut=debut,
                    date_fin=fin,
                    statut="en_attente",
                )
            )
        except IntegrityError as exc:
            diagnostic = getattr(exc.orig, "diag", None)
            if getattr(diagnostic, "constraint_name", None) == "ex_reservations_item_creneau":
                raise ConflitMetier("Ce créneau est déjà réservé") from exc
            raise

    def annuler(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        reservation = self.get(reservation_id)
        if reservation.statut == "en_attente":
            if current_user_id != reservation.borrower_id:
                raise AccesRefuse("Seul l'emprunteur peut annuler une demande en attente")
        elif current_user_id not in (reservation.borrower_id, reservation.item.owner_id):
            raise AccesRefuse("Seuls l'emprunteur et le propriétaire peuvent annuler cette réservation")
        if reservation.statut not in ("en_attente", "active"):
            raise ConflitMetier(
                f"Seule une demande en attente ou une réservation active peut être annulée "
                f"(statut actuel : {reservation.statut})"
            )
        reservation.statut = "annulee"
        return self.reservations.save(reservation)

    def accepter(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        reservation = self.get(reservation_id)
        if current_user_id != reservation.item.owner_id:
            raise AccesRefuse("Seul le propriétaire du matériel peut accepter cette demande")
        if reservation.statut != "en_attente":
            raise ConflitMetier("Seule une demande en attente peut être acceptée")
        reservation.statut = "a_payer"
        return self.reservations.save(reservation)

    def refuser(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        reservation = self.get(reservation_id)
        if current_user_id != reservation.item.owner_id:
            raise AccesRefuse("Seul le propriétaire du matériel peut refuser cette demande")
        if reservation.statut != "en_attente":
            raise ConflitMetier("Seule une demande en attente peut être refusée")
        reservation.statut = "refusee"
        return self.reservations.save(reservation)

    def terminer(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        """Clôturer le prêt : le matériel est revenu (prérequis de la feature avis)."""
        reservation = self.get(reservation_id)
        # Seul le prêteur sait que le matériel est revenu
        if current_user_id != reservation.item.owner_id:
            raise AccesRefuse("Seul le propriétaire du matériel peut clôturer ce prêt")
        if reservation.statut != "active":
            raise ConflitMetier(
                f"Seul un prêt en cours peut être clôturé (statut actuel : {reservation.statut})"
            )
        reservation.statut = "terminee"
        return self.reservations.save(reservation)

    def changer_statut(self, reservation_id: int, statut: str, *, current_user_id: int) -> Reservation:
        if statut == "active":
            return self.accepter(reservation_id, current_user_id=current_user_id)
        if statut == "refusee":
            return self.refuser(reservation_id, current_user_id=current_user_id)
        if statut == "annulee":
            return self.annuler(reservation_id, current_user_id=current_user_id)
        if statut == "terminee":
            return self.terminer(reservation_id, current_user_id=current_user_id)
        raise ConflitMetier(f"Transition de statut inconnue : {statut}")
