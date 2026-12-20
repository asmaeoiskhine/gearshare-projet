from dataclasses import dataclass
from datetime import date

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AccesRefuse, ConflitMetier, RessourceIntrouvable
from app.models.avis import Avis
from app.models.item import Item
from app.models.reservation import Reservation
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.services.regles_reservation import (
    est_concerne,
    est_permis,
    statut_affiche,
    verifier_acceptation,
    verifier_annulation,
    verifier_avis,
    verifier_cloture,
    verifier_paiement,
    verifier_refus,
    verifier_reservation,
)


@dataclass(frozen=True)
class Creneau:
    """Une réservation vue depuis la page de l'objet : sans l'emprunteur."""

    id: int
    date_debut: date
    date_fin: date
    statut: str
    peut_accepter: bool
    peut_refuser: bool
    peut_payer: bool
    peut_annuler: bool
    peut_cloturer: bool
    peut_laisser_avis: bool


@dataclass(frozen=True)
class Pret:
    """Une réservation vue par le propriétaire de l'objet."""

    id: int
    date_debut: date
    date_fin: date
    statut: str
    emprunteur: str
    avis: Avis | None


@dataclass(frozen=True)
class PretsParItem:
    item: Item
    prets: list[Pret]


@dataclass(frozen=True)
class Emprunt:
    """Une réservation vue par l'emprunteur."""

    id: int
    item: Item
    proprietaire: str
    date_debut: date
    date_fin: date
    statut: str
    avis: Avis | None


class ReservationService:
    """Règles métier des réservations. Ne connaît ni HTTP ni SQL."""

    def __init__(self, reservations: ReservationRepository, items: ItemRepository) -> None:
        self.reservations = reservations
        self.items = items

    def _get(self, reservation_id: int) -> Reservation:
        # Privée : elle ne vérifie aucun droit. Pour lire une réservation, voir `consulter`.
        reservation = self.reservations.get(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        return reservation

    def _get_pour_modifier(self, reservation_id: int) -> Reservation:
        # Verrouillée et relue : le statut vérifié est encore vrai au moment de l'écriture.
        reservation = self.reservations.get_for_update(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        return reservation

    def consulter(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        reservation = self._get(reservation_id)
        if not est_concerne(reservation, current_user_id):
            raise AccesRefuse("Cette réservation ne vous concerne pas")
        return reservation

    def lister(
        self, *, current_user_id: int, item_id: int | None, skip: int, limit: int
    ) -> list[Reservation]:
        return self.reservations.list_concernant(
            current_user_id, item_id=item_id, skip=skip, limit=limit
        )

    def creneaux(self, item_id: int, *, current_user_id: int, aujourdhui: date) -> list[Creneau]:
        if self.items.get(item_id) is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        return [
            Creneau(
                id=r.id,
                date_debut=r.date_debut,
                date_fin=r.date_fin,
                statut=statut_affiche(r, aujourdhui),
                peut_accepter=est_permis(verifier_acceptation, r, current_user_id),
                peut_refuser=est_permis(verifier_refus, r, current_user_id),
                peut_payer=est_permis(verifier_paiement, r, current_user_id),
                peut_annuler=est_permis(verifier_annulation, r, current_user_id, aujourdhui),
                peut_cloturer=est_permis(verifier_cloture, r, current_user_id),
                peut_laisser_avis=est_permis(verifier_avis, r, current_user_id, r.avis),
            )
            for r in self.reservations.list_creneaux(item_id)
        ]

    def peut_reserver(self, item_id: int, *, current_user_id: int) -> bool:
        item = self.items.get(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        return est_permis(verifier_reservation, item, current_user_id)

    def mes_prets(self, *, current_user_id: int, aujourdhui: date) -> list[PretsParItem]:
        # Les réservations arrivent de la plus récente à la plus ancienne. Un dict garde
        # l'ordre d'insertion : les objets sont donc classés par leur prêt le plus récent.
        par_item: dict[int, PretsParItem] = {}
        for r in self.reservations.list_prets(current_user_id):
            groupe = par_item.setdefault(r.item_id, PretsParItem(item=r.item, prets=[]))
            groupe.prets.append(
                Pret(
                    id=r.id,
                    date_debut=r.date_debut,
                    date_fin=r.date_fin,
                    statut=statut_affiche(r, aujourdhui),
                    emprunteur=r.borrower.display_name,
                    avis=r.avis,
                )
            )
        return list(par_item.values())

    def mes_emprunts(self, *, current_user_id: int, aujourdhui: date) -> list[Emprunt]:
        return [
            Emprunt(
                id=r.id,
                item=r.item,
                proprietaire=r.item.owner.display_name,
                date_debut=r.date_debut,
                date_fin=r.date_fin,
                statut=statut_affiche(r, aujourdhui),
                avis=r.avis,
            )
            for r in self.reservations.list_emprunts(current_user_id)
        ]

    def creer(self, *, item_id: int, borrower_id: int, debut: date, fin: date) -> Reservation:
        item = self.items.get_for_share(item_id)
        if item is None:
            raise RessourceIntrouvable(f"Item {item_id} introuvable")
        verifier_reservation(item, borrower_id)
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

    def annuler(
        self, reservation_id: int, *, current_user_id: int, aujourdhui: date
    ) -> Reservation:
        reservation = self._get_pour_modifier(reservation_id)
        verifier_annulation(reservation, current_user_id, aujourdhui)
        reservation.statut = "annulee"
        return self.reservations.save(reservation)

    def accepter(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        """Accepter ne confirme pas le prêt : il reste à payer (feature paiement-stripe)."""
        reservation = self._get_pour_modifier(reservation_id)
        verifier_acceptation(reservation, current_user_id)
        reservation.statut = "a_payer"
        return self.reservations.save(reservation)

    def refuser(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        reservation = self._get_pour_modifier(reservation_id)
        verifier_refus(reservation, current_user_id)
        reservation.statut = "refusee"
        return self.reservations.save(reservation)

    def terminer(self, reservation_id: int, *, current_user_id: int) -> Reservation:
        """Clôturer le prêt : le matériel est revenu (prérequis de la feature avis)."""
        reservation = self._get_pour_modifier(reservation_id)
        verifier_cloture(reservation, current_user_id)
        reservation.statut = "terminee"
        return self.reservations.save(reservation)

    def changer_statut(
        self, reservation_id: int, statut: str, *, current_user_id: int, aujourdhui: date
    ) -> Reservation:
        if statut == "active":
            return self.accepter(reservation_id, current_user_id=current_user_id)
        if statut == "refusee":
            return self.refuser(reservation_id, current_user_id=current_user_id)
        if statut == "annulee":
            return self.annuler(
                reservation_id, current_user_id=current_user_id, aujourdhui=aujourdhui
            )
        if statut == "terminee":
            return self.terminer(reservation_id, current_user_id=current_user_id)
        raise ConflitMetier(f"Transition de statut inconnue : {statut}")
