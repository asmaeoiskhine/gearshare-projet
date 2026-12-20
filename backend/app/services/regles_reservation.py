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

# Acceptée par le prêteur et pas encore terminée. Tant qu'une réservation est engagée, on ne peut
# supprimer ni l'objet, ni le compte du prêteur, ni celui de l'emprunteur.
STATUTS_ENGAGES = ("a_payer", "active")


def est_concerne(reservation: Reservation, user_id: int) -> bool:
    """L'emprunteur et le propriétaire du matériel, personne d'autre."""
    return user_id in (reservation.borrower_id, reservation.item.owner_id)


def verifier_reservation(item: Item, user_id: int) -> None:
    """Ce qui ne dépend pas des dates. Le chevauchement est vérifié à la création."""
    if item.owner_id == user_id:
        raise ConflitMetier("Vous ne pouvez pas réserver votre propre matériel")
    if item.retire:
        raise ConflitMetier("Cet objet n'est plus proposé")
    if not item.disponible:
        raise ConflitMetier("Ce matériel n'est pas disponible")


def verifier_acceptation(reservation: Reservation, user_id: int) -> None:
    if user_id != reservation.item.owner_id:
        raise AccesRefuse("Seul le propriétaire du matériel peut accepter cette demande")
    if reservation.statut != "en_attente":
        raise ConflitMetier("Seule une demande en attente peut être acceptée")


def verifier_refus(reservation: Reservation, user_id: int) -> None:
    if user_id != reservation.item.owner_id:
        raise AccesRefuse("Seul le propriétaire du matériel peut refuser cette demande")
    if reservation.statut != "en_attente":
        raise ConflitMetier("Seule une demande en attente peut être refusée")


def verifier_paiement(reservation: Reservation, user_id: int) -> None:
    """Ce qui ne dépend pas de Stripe. Les clés et la session sont vérifiées au paiement."""
    if reservation.borrower_id != user_id:
        raise AccesRefuse("Seul l'emprunteur peut payer cette réservation")
    if reservation.statut != "a_payer":
        raise ConflitMetier("Seule une réservation acceptée en attente de paiement peut être payée")


def verifier_annulation(reservation: Reservation, user_id: int, aujourdhui: date) -> None:
    if reservation.statut == "en_attente":
        # Le propriétaire ne retire pas une demande : il la refuse.
        if user_id != reservation.borrower_id:
            raise AccesRefuse("Seul l'emprunteur peut annuler une demande en attente")
    elif not est_concerne(reservation, user_id):
        raise AccesRefuse("Seuls l'emprunteur et le propriétaire peuvent annuler cette réservation")
    if reservation.statut not in ("en_attente", "active"):
        raise ConflitMetier(
            f"Seule une demande en attente ou une réservation active peut être annulée "
            f"(statut actuel : {reservation.statut})"
        )
    # Sinon, l'emprunteur pourrait garder l'objet, annuler, puis supprimer son compte.
    commence = reservation.statut == "active" and aujourdhui >= reservation.date_debut
    if commence and user_id != reservation.item.owner_id:
        raise ConflitMetier(
            "Ce prêt a commencé : seul le propriétaire du matériel peut maintenant "
            "l'annuler ou le clôturer"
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
        return reservation.statut  # demande, refusée, annulée ou terminée : les dates ne comptent pas
    if aujourdhui < reservation.date_debut:
        return "a_venir"
    if aujourdhui <= reservation.date_fin:
        return "en_cours"
    return "a_cloturer"
