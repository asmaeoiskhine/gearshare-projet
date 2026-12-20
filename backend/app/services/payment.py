import logging
from datetime import date
from decimal import Decimal
from typing import Any

import stripe

from app.core.config import settings
from app.core.exceptions import (
    AccesRefuse,
    ConflitMetier,
    PaiementIndisponible,
    RessourceIntrouvable,
    WebhookInvalide,
)
from app.models.payment import Payment
from app.repositories.payment import PaymentRepository
from app.repositories.reservation import ReservationRepository

logger = logging.getLogger(__name__)
EVENEMENTS_STRIPE_GERES = {"checkout.session.completed", "checkout.session.expired"}


def _jours(debut: date, fin: date) -> int:
    return (fin - debut).days


def _prix_centimes(tarif_jour: Decimal, jours: int) -> int:
    centimes_jour = (tarif_jour * Decimal("100")).to_integral_exact()
    return int(centimes_jour) * jours


class PaymentService:
    """Règles métier du paiement par carte via Checkout hébergé par Stripe."""

    def __init__(
        self, reservations: ReservationRepository, payments: PaymentRepository
    ) -> None:
        self.reservations = reservations
        self.payments = payments

    def _stripe_key(self) -> str:
        key = settings.stripe_secret_key
        if not key or not key.startswith("sk_test_") or not settings.stripe_webhook_secret:
            raise PaiementIndisponible(
                "Les paiements de démonstration nécessitent une clé Stripe de test "
                "et le secret du webhook."
            )
        return key

    def creer_checkout(self, reservation_id: int, *, current_user_id: int) -> str:
        key = self._stripe_key()
        reservation = self.reservations.get_for_update(reservation_id)
        if reservation is None:
            raise RessourceIntrouvable(f"Réservation {reservation_id} introuvable")
        if reservation.borrower_id != current_user_id:
            raise AccesRefuse("Seul l'emprunteur peut payer cette réservation")
        if reservation.statut != "a_payer":
            raise ConflitMetier("Seule une réservation acceptée en attente de paiement peut être payée")

        dernier = self.payments.latest_for_reservation(reservation.id)
        client = stripe.StripeClient(key)
        if dernier is not None and dernier.status == "payee":
            raise ConflitMetier("Cette réservation est déjà payée")
        if dernier is not None and dernier.status == "en_attente":
            if not dernier.stripe_session_id or not dernier.checkout_url:
                raise PaiementIndisponible("La session de paiement est incomplète.")
            try:
                session_existante = client.v1.checkout.sessions.retrieve(
                    dernier.stripe_session_id
                )
            except stripe.StripeError as exc:
                logger.exception("Impossible de vérifier la session Stripe existante")
                raise PaiementIndisponible("Stripe est momentanément indisponible.") from exc
            if session_existante.status == "open":
                return dernier.checkout_url
            if session_existante.status == "complete":
                raise ConflitMetier("Le paiement est en cours de confirmation.")
            dernier.status = "expiree"
            self.payments.save(dernier)

        attempt = dernier.attempt + 1 if dernier is not None else 1
        jours = _jours(reservation.date_debut, reservation.date_fin)
        amount_cents = _prix_centimes(reservation.item.tarif_jour, jours)
        payment = self.payments.add(
            Payment(
                reservation_id=reservation.id,
                attempt=attempt,
                amount_cents=amount_cents,
                currency="eur",
                status="en_attente",
            )
        )
        base_url = settings.frontend_base_url.rstrip("/")
        try:
            session = client.v1.checkout.sessions.create(
                {
                    "mode": "payment",
                    "payment_method_types": ["card"],
                    "line_items": [
                        {
                            "price_data": {
                                "currency": "eur",
                                "product_data": {"name": reservation.item.titre},
                                "unit_amount": amount_cents,
                            },
                            "quantity": 1,
                        }
                    ],
                    "success_url": f"{base_url}/items/{reservation.item_id}?paiement=retour",
                    "cancel_url": f"{base_url}/items/{reservation.item_id}?paiement=annule",
                    "client_reference_id": str(reservation.id),
                    "metadata": {
                        "reservation_id": str(reservation.id),
                        "payment_attempt": str(attempt),
                    },
                },
                options={
                    "idempotency_key": f"gearshare-reservation-{reservation.id}-attempt-{attempt}"
                },
            )
        except stripe.StripeError as exc:
            logger.exception("Stripe n'a pas pu créer la session Checkout")
            raise PaiementIndisponible("Stripe est momentanément indisponible.") from exc
        if not session.id or not session.url:
            logger.error("Stripe a créé une session Checkout sans identifiant ou URL")
            raise PaiementIndisponible("Stripe a renvoyé une session de paiement incomplète.")
        payment.stripe_session_id = session.id
        payment.checkout_url = session.url
        self.payments.save(payment)
        return session.url

    def traiter_webhook(self, event: dict[str, Any]) -> None:
        event_id = event.get("id")
        event_type = event.get("type")
        if not isinstance(event_id, str) or not isinstance(event_type, str):
            raise WebhookInvalide("Événement Stripe incomplet.")
        if event_type not in EVENEMENTS_STRIPE_GERES:
            return
        if not self.payments.record_event_if_new(event_id):
            return

        try:
            session = event["data"]["object"]
            metadata_reservation_id = int(session["metadata"]["reservation_id"])
            payment_attempt = int(session["metadata"]["payment_attempt"])
        except (KeyError, TypeError, ValueError) as exc:
            raise WebhookInvalide("Métadonnées de paiement Stripe invalides.") from exc

        payment = self.payments.get_for_attempt(
            metadata_reservation_id, payment_attempt
        )
        if payment is None:
            raise WebhookInvalide("Paiement GearShare introuvable pour cet événement.")
        if (
            session.get("id") != payment.stripe_session_id
            or session.get("client_reference_id") != str(payment.reservation_id)
            or session.get("currency") != payment.currency
            or session.get("amount_total") != payment.amount_cents
            or session.get("mode") != "payment"
            or session.get("livemode") is not False
        ):
            raise WebhookInvalide(
                "La session Stripe ne correspond pas au paiement test attendu."
            )

        reservation = self.reservations.get_for_update(payment.reservation_id)
        if reservation is None:
            raise WebhookInvalide("Réservation associée au paiement introuvable.")

        if event_type == "checkout.session.expired":
            if payment.status == "en_attente":
                payment.status = "expiree"
                self.payments.save(payment)
            return

        if session.get("payment_status") != "paid":
            raise WebhookInvalide("La session Checkout n'indique pas un paiement confirmé.")
        if payment.status == "payee" and reservation.statut == "active":
            return
        if reservation.statut != "a_payer":
            raise WebhookInvalide("La réservation n'attend plus ce paiement.")

        payment.status = "payee"
        payment_intent = session.get("payment_intent")
        if isinstance(payment_intent, str):
            payment.stripe_payment_intent_id = payment_intent
        reservation.statut = "active"
        self.payments.save(payment)
