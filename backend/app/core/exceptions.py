"""Exceptions métier. Aucune ne connaît HTTP : la traduction en code de statut
est faite une seule fois, dans app/main.py."""

from typing import Any


class DomainError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class RessourceIntrouvable(DomainError):
    """La ressource demandée n'existe pas."""


class ConflitMetier(DomainError):
    """L'action contredit une règle métier (créneau pris, déjà annulée...)."""


class SuppressionBloquee(ConflitMetier):
    """Des réservations engagées empêchent de supprimer le compte. `reservations` les décrit."""

    def __init__(self, reservations: list[Any]) -> None:
        super().__init__("Des réservations empêchent la suppression de votre compte.")
        self.reservations = reservations


class AccesRefuse(DomainError):
    """L'utilisateur n'a pas le droit de faire cette action."""


class EmailDejaUtilise(DomainError):
    """Un compte existe déjà avec cet email (inscription ou changement d'email)."""


class CompteSupprime(DomainError):
    """Le compte a été supprimé pendant la requête : l'utilisateur n'est plus connecté."""

    def __init__(self) -> None:
        super().__init__("Identifiants invalides")


class PaiementIndisponible(DomainError):
    """Le prestataire de paiement ne peut pas traiter la demande."""


class WebhookInvalide(DomainError):
    """Le webhook ne correspond pas à un événement Stripe valide."""
