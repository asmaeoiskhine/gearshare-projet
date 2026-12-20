import stripe
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, DbSession, get_current_user
from app.core.config import settings
from app.core.exceptions import PaiementIndisponible, WebhookInvalide
from app.repositories.payment import PaymentRepository
from app.repositories.reservation import ReservationRepository
from app.schemas.payment import CheckoutSessionRead
from app.services.payment import PaymentService

checkout_router = APIRouter(
    prefix="/reservations",
    tags=["payments"],
    dependencies=[Depends(get_current_user)],
)
webhook_router = APIRouter(prefix="/paiements/stripe", tags=["payments"])


def get_payment_service(db: DbSession) -> PaymentService:
    return PaymentService(ReservationRepository(db), PaymentRepository(db))


@checkout_router.post("/{reservation_id}/paiement", response_model=CheckoutSessionRead)
def create_checkout(
    reservation_id: Annotated[int, Path(ge=1)],
    current_user: CurrentUser,
    service: PaymentService = Depends(get_payment_service),
) -> CheckoutSessionRead:
    return CheckoutSessionRead(
        checkout_url=service.creer_checkout(
            reservation_id, current_user_id=current_user.id
        )
    )


@webhook_router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: DbSession,
    signature: str | None = Header(default=None, alias="Stripe-Signature"),
) -> JSONResponse:
    secret = settings.stripe_webhook_secret
    if not secret:
        raise PaiementIndisponible("Le secret du webhook Stripe n'est pas configuré.")
    if not signature:
        raise WebhookInvalide("En-tête Stripe-Signature manquant.")
    payload = await request.body()
    try:
        event = stripe.Webhook.construct_event(payload, signature, secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise WebhookInvalide("Signature Stripe invalide.") from exc
    service = PaymentService(ReservationRepository(db), PaymentRepository(db))
    # Dans un thread : traiter_webhook peut attendre le verrou d'une réservation. Dans la boucle
    # d'événements, cette attente figerait tout le serveur, y compris la requête qui tient ce
    # verrou et qui doit finir pour le libérer.
    await run_in_threadpool(service.traiter_webhook, event.to_dict())
    return JSONResponse({"status": "ok"})
