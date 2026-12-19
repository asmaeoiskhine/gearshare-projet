"""Qui peut faire quoi sur une réservation, et dans quel état elle est.

Les règles sont écrites une seule fois. Les actions appellent les fonctions `verifier_...`,
qui lèvent une exception métier. L'affichage (« peut annuler »...) appelle les mêmes
fonctions à travers `est_permis`.

Ordre des vérifications : le droit d'abord, l'état ensuite. On ne révèle pas l'état d'une
réservation à quelqu'un qui n'a pas le droit d'y toucher.
"""
from collections.abc import Callable
from datetime import date
from typing import Any

from app.core.exceptions import AccesRefuse, ConflitMetier, DomainError
from app.models.avis import Avis
from app.models.item import Item
from app.models.reservation import Reservation


def est_concerne(reservation: Reservation, user_id: int) -> bool:
    """L'emprunteur et le propriétaire du matériel, personne d'autre."""
    return user_id in (reservation.borrower_id, reservation.item.owner_id)


def verifier_reservation(item: Item, user_id: int) -> None:
    """Ce qui ne dépend pas des dates. Le chevauchement est vérifié à la création."""
    if item.owner_id == user_id:
        raise ConflitMetier("Vous ne pouvez pas réserver votre propre matériel")
    if not item.disponible:
        raise ConflitMetier("Ce matériel n'est pas disponible")


def verifier_annulation(reservation: Reservation, user_id: int) -> None:
    if not est_concerne(reservation, user_id):
        raise AccesRefuse("Seuls l'emprunteur et le propriétaire peuvent annuler cette réservation")
    if reservation.statut != "active":
        raise ConflitMetier(
            f"Seule une réservation active peut être annulée (statut actuel : {reservation.statut})"
        )


def verifier_cloture(reservation: Reservation, user_id: int) -> None:
    # Seul le prêteur sait que le matériel est revenu
    if user_id != reservation.item.owner_id:
        raise AccesRefuse("Seul le propriétaire du matériel peut clôturer ce prêt")
    if reservation.statut != "active":
        raise ConflitMetier(
            f"Seul un prêt en cours peut être clôturé (statut actuel : {reservation.statut})"
        )


def verifier_avis(reservation: Reservation, user_id: int, avis_existant: Avis | None) -> None:
    if reservation.borrower_id != user_id:
        raise AccesRefuse("Seul l'emprunteur peut laisser un avis sur ce prêt")
    if reservation.statut != "terminee":
        raise ConflitMetier("On ne peut noter qu'un prêt terminé")
    if avis_existant is not None:
        raise ConflitMetier("Vous avez déjà laissé un avis sur ce prêt")


def est_permis(verifier: Callable[..., None], *args: Any) -> bool:
    """Vrai si la règle `verifier` accepte l'action."""
    try:
        verifier(*args)
    except DomainError:
        return False
    return True


def statut_affiche(reservation: Reservation, aujourdhui: date) -> str:
    """Le statut vu par l'utilisateur : une réservation active se précise avec les dates."""
    if reservation.statut != "active":
        return reservation.statut  # "terminee" ou "annulee", quelles que soient les dates
    if aujourdhui < reservation.date_debut:
        return "a_venir"
    if aujourdhui <= reservation.date_fin:
        return "en_cours"
    return "a_cloturer"
