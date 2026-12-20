from dataclasses import dataclass
from datetime import date
from typing import Literal

from app.core.exceptions import SuppressionBloquee
from app.models.item import Item
from app.models.reservation import Reservation
from app.models.user import User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.repositories.user import UserRepository
from app.services.compte import CompteService
from app.services.regles_reservation import STATUTS_ENGAGES, statut_affiche

# Seulement pour l'affichage. Un compte supprimé se reconnaît à `User.supprime`.
NOM_COMPTE_SUPPRIME = "Utilisateur supprimé"


@dataclass(frozen=True)
class ObjetReserve:
    id: int
    titre: str


@dataclass(frozen=True)
class ReservationBloquante:
    """Une réservation à régler avant de pouvoir supprimer son compte.

    Seulement des valeurs, aucun modèle SQLAlchemy : le refus annule la transaction, et un modèle
    ne serait plus lisible au moment de construire la réponse."""

    id: int
    item: ObjetReserve
    date_debut: date
    date_fin: date
    statut: str
    role: Literal["preteur", "emprunteur"]


class SuppressionCompteService:
    """Supprimer son compte : on anonymise l'utilisateur, les autres gardent leur historique."""

    def __init__(
        self,
        compte: CompteService,
        users: UserRepository,
        items: ItemRepository,
        reservations: ReservationRepository,
    ) -> None:
        self.compte = compte
        self.users = users
        self.items = items
        self.reservations = reservations

    def supprimer(self, user: User, *, mot_de_passe: str, aujourdhui: date) -> None:
        # Verrous : le compte, ses objets, puis les réservations. Rien n'est modifié avant la
        # dernière vérification.
        self.compte.verifier_mot_de_passe(user, mot_de_passe)
        items = self.items.list_by_owner_for_update(user.id)
        ouvertes = self.reservations.list_ouvertes_de_l_utilisateur_for_update(
            user.id, [item.id for item in items]
        )
        self._verifier_rien_d_engage(ouvertes, user.id, aujourdhui)

        for demande in ouvertes:  # il ne reste que des demandes en attente
            demande.statut = "annulee" if demande.borrower_id == user.id else "refusee"
        self._retirer(items)
        self.users.anonymiser(user, nom=NOM_COMPTE_SUPPRIME)

    def _verifier_rien_d_engage(
        self, ouvertes: list[Reservation], user_id: int, aujourdhui: date
    ) -> None:
        engagees = [r for r in ouvertes if r.statut in STATUTS_ENGAGES]
        if engagees:
            raise SuppressionBloquee(
                [
                    ReservationBloquante(
                        id=r.id,
                        item=ObjetReserve(id=r.item.id, titre=r.item.titre),
                        date_debut=r.date_debut,
                        date_fin=r.date_fin,
                        statut=statut_affiche(r, aujourdhui),
                        role="preteur" if r.item.owner_id == user_id else "emprunteur",
                    )
                    for r in sorted(engagees, key=lambda r: (r.date_debut, r.id))
                ]
            )

    def _retirer(self, items: list[Item]) -> None:
        """Un objet déjà demandé reste, pour l'historique des autres, sans sa description (un
        texte libre peut contenir des données personnelles). Les autres sont effacés."""
        a_garder = self.items.ids_avec_reservation([item.id for item in items])
        for item in items:
            if item.id in a_garder:
                item.description = None
            else:
                self.items.delete(item)
