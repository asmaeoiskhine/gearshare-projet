"""Importe Base ET tous les modèles.

Indispensable pour Alembic : il compare Base.metadata au schéma réel. Une table
dont le module n'est jamais importé est invisible pour lui, et --autogenerate
proposerait de la supprimer.
"""
from app.models.avis import Avis
from app.models.base import Base
from app.models.item import Item
from app.models.payment import Payment, StripeEvent
from app.models.reservation import Reservation
from app.models.user import User

__all__ = ["Avis", "Base", "Item", "Payment", "Reservation", "StripeEvent", "User"]
