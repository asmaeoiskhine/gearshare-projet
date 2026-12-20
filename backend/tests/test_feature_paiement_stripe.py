import asyncio
from types import SimpleNamespace

import stripe
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Payment, Reservation, StripeEvent
from app.services.payment import PaymentService


class FakeCheckoutSessions:
    def __init__(self) -> None:
        self.created: list[tuple[dict, dict]] = []
        self.retrieved_status = "open"
        self.fail_after_creation_once = False
        self.responses_by_key: dict[str, SimpleNamespace] = {}

    def create(self, params: dict, options: dict) -> SimpleNamespace:
        self.created.append((params, options))
        key = options["idempotency_key"]
        response = self.responses_by_key.get(key)
        if response is None:
            session_id = f"cs_test_demo_{len(self.created)}"
            response = SimpleNamespace(
                id=session_id, url=f"https://checkout.stripe.test/{session_id}"
            )
            self.responses_by_key[key] = response
        if self.fail_after_creation_once:
            self.fail_after_creation_once = False
            raise stripe.APIConnectionError("simulated lost response")
        return response

    def retrieve(self, session_id: str) -> SimpleNamespace:
        assert session_id.startswith("cs_test_demo_")
        return SimpleNamespace(status=self.retrieved_status)


class FakeStripeClient:
    sessions = FakeCheckoutSessions()

    def __init__(self, api_key: str) -> None:
        assert api_key.startswith("sk_test_")
        self.v1 = SimpleNamespace(
            checkout=SimpleNamespace(sessions=self.sessions)
        )


def _configure_stripe(monkeypatch) -> None:
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test_example")
    monkeypatch.setattr(settings, "stripe_webhook_secret", "whsec_example")
    monkeypatch.setattr(settings, "frontend_base_url", "http://localhost:8080")
    FakeStripeClient.sessions = FakeCheckoutSessions()
    monkeypatch.setattr("app.services.payment.stripe.StripeClient", FakeStripeClient)


def _signed_event(monkeypatch, event: dict) -> None:
    class FakeEvent:
        def to_dict(self) -> dict:
            return event

    monkeypatch.setattr(
        stripe.Webhook,
        "construct_event",
        staticmethod(lambda payload, signature, secret: FakeEvent()),
    )


def _checkout(
    client_bob: TestClient, reservation: Reservation
) -> dict:
    response = client_bob.post(f"/reservations/{reservation.id}/paiement")
    assert response.status_code == 200
    return response.json()


def test_ac_01_acceptation_ne_confirme_pas_le_pret_sans_paiement(
    client_alice: TestClient, reservation_en_attente: Reservation
) -> None:
    response = client_alice.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "active"}
    )

    assert response.status_code == 200
    assert response.json()["statut"] == "a_payer"


def test_ac_02_checkout_calcul_le_montant_cote_serveur_et_reutilise_la_session(
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()

    premier = _checkout(client_bob, reservation_en_attente)
    second = _checkout(client_bob, reservation_en_attente)

    assert premier == second == {
        "checkout_url": "https://checkout.stripe.test/cs_test_demo_1"
    }
    params, options = FakeStripeClient.sessions.created[0]
    assert params["payment_method_types"] == ["card"]
    assert params["line_items"][0]["price_data"]["unit_amount"] == 3400
    assert params["metadata"]["reservation_id"] == str(reservation_en_attente.id)
    assert options["idempotency_key"] == (
        f"gearshare-reservation-{reservation_en_attente.id}-attempt-1"
    )
    assert len(FakeStripeClient.sessions.created) == 1
    assert db.scalar(select(Payment)).amount_cents == 3400


def test_reprise_apres_timeout_reutilise_la_meme_cle_idempotente(
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()
    FakeStripeClient.sessions.fail_after_creation_once = True
    savepoint = db.begin_nested()

    failed = client_bob.post(f"/reservations/{reservation_en_attente.id}/paiement")
    savepoint.rollback()
    db.refresh(reservation_en_attente)
    retried = _checkout(client_bob, reservation_en_attente)

    assert failed.status_code == 503
    assert retried["checkout_url"] == "https://checkout.stripe.test/cs_test_demo_1"
    assert FakeStripeClient.sessions.created[0] == FakeStripeClient.sessions.created[1]
    assert db.scalar(select(Payment)).attempt == 1


def test_ac_02_seul_emprunteur_peut_demarrer_checkout(
    client_alice: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()

    response = client_alice.post(
        f"/reservations/{reservation_en_attente.id}/paiement"
    )

    assert response.status_code == 403
    assert db.scalar(select(Payment)) is None


@pytest.mark.parametrize("stripe_key", [None, "sk_live_not_allowed"])
def test_ac_05_cle_absente_ou_live_ne_declenche_aucun_paiement(
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
    stripe_key: str | None,
) -> None:
    monkeypatch.setattr(settings, "stripe_secret_key", stripe_key)
    reservation_en_attente.statut = "a_payer"
    db.flush()

    response = client_bob.post(
        f"/reservations/{reservation_en_attente.id}/paiement"
    )

    assert response.status_code == 503
    assert db.scalar(select(Payment)) is None


def test_ac_03_webhook_signe_confirme_et_un_rejeu_est_idempotent(
    client_alice: TestClient,
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()
    _checkout(client_bob, reservation_en_attente)
    payment = db.scalar(select(Payment))
    event = {
        "id": "evt_test_paid",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": payment.stripe_session_id,
                "metadata": {
                    "reservation_id": str(reservation_en_attente.id),
                    "payment_attempt": str(payment.attempt),
                },
                "client_reference_id": str(reservation_en_attente.id),
                "currency": "eur",
                "amount_total": 3400,
                "mode": "payment",
                "livemode": False,
                "payment_status": "paid",
                "payment_intent": "pi_test_demo",
            }
        },
    }
    _signed_event(monkeypatch, event)

    first = client_alice.post(
        "/paiements/stripe/webhook",
        content=b"signed payload",
        headers={"Stripe-Signature": "test-signature"},
    )
    repeated = client_alice.post(
        "/paiements/stripe/webhook",
        content=b"signed payload",
        headers={"Stripe-Signature": "test-signature"},
    )

    assert first.status_code == repeated.status_code == 200
    db.refresh(reservation_en_attente)
    db.refresh(payment)
    assert reservation_en_attente.statut == "active"
    assert payment.status == "payee"
    assert payment.stripe_payment_intent_id == "pi_test_demo"
    assert db.scalar(select(StripeEvent).where(StripeEvent.id == "evt_test_paid")) is not None


def test_ac_04_webhook_invalide_ou_montant_incoherent_ne_confirme_pas(
    client_alice: TestClient,
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()
    _checkout(client_bob, reservation_en_attente)
    payment = db.scalar(select(Payment))
    event = {
        "id": "evt_test_wrong_amount",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "id": payment.stripe_session_id,
                "metadata": {
                    "reservation_id": str(reservation_en_attente.id),
                    "payment_attempt": str(payment.attempt),
                },
                "client_reference_id": str(reservation_en_attente.id),
                "currency": "eur",
                "amount_total": 1,
                "mode": "payment",
                "livemode": False,
                "payment_status": "paid",
            }
        },
    }
    _signed_event(monkeypatch, event)

    response = client_alice.post(
        "/paiements/stripe/webhook",
        content=b"signed payload",
        headers={"Stripe-Signature": "test-signature"},
    )

    assert response.status_code == 400
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "a_payer"
    assert payment.status == "en_attente"


def test_ac_04_signature_invalide_ne_confirme_pas_la_reservation(
    client_alice: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()

    response = client_alice.post(
        "/paiements/stripe/webhook",
        content=b"{}",
        headers={"Stripe-Signature": "invalid"},
    )

    assert response.status_code == 400
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "a_payer"


def test_session_expiree_permet_une_nouvelle_tentative(
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    monkeypatch,
) -> None:
    _configure_stripe(monkeypatch)
    reservation_en_attente.statut = "a_payer"
    db.flush()
    _checkout(client_bob, reservation_en_attente)
    FakeStripeClient.sessions.retrieved_status = "expired"

    retry = _checkout(client_bob, reservation_en_attente)

    assert retry["checkout_url"] == "https://checkout.stripe.test/cs_test_demo_2"
    payments = list(db.scalars(select(Payment).order_by(Payment.attempt)))
    assert [payment.status for payment in payments] == ["expiree", "en_attente"]
    assert len(FakeStripeClient.sessions.created) == 2


def test_le_webhook_ne_bloque_pas_la_boucle_d_evenements(client: TestClient, monkeypatch) -> None:
    """Le traitement peut attendre un verrou : dans la boucle, il figerait tout le serveur."""
    _configure_stripe(monkeypatch)
    _signed_event(monkeypatch, {"id": "evt_boucle", "type": "checkout.session.completed"})
    dans_la_boucle = []

    def traiter(self: PaymentService, event: dict) -> None:
        try:
            asyncio.get_running_loop()
            dans_la_boucle.append(True)
        except RuntimeError:  # aucune boucle dans ce thread
            dans_la_boucle.append(False)

    monkeypatch.setattr(PaymentService, "traiter_webhook", traiter)

    response = client.post(
        "/paiements/stripe/webhook", content=b"{}", headers={"Stripe-Signature": "signature"}
    )

    assert response.status_code == 200
    assert dans_la_boucle == [False]
