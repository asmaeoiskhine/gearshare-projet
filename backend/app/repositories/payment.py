from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.payment import Payment, StripeEvent


class PaymentRepository:
    """Accès aux données des paiements. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def latest_for_reservation(self, reservation_id: int) -> Payment | None:
        stmt = (
            select(Payment)
            .where(Payment.reservation_id == reservation_id)
            .order_by(Payment.attempt.desc())
            .limit(1)
        )
        return self.db.scalar(stmt)

    def get_for_attempt(self, reservation_id: int, attempt: int) -> Payment | None:
        stmt = select(Payment).where(
            Payment.reservation_id == reservation_id,
            Payment.attempt == attempt,
        )
        return self.db.scalar(stmt)

    def add(self, payment: Payment) -> Payment:
        self.db.add(payment)
        self.db.flush()
        return payment

    def save(self, payment: Payment) -> Payment:
        self.db.flush()
        return payment

    def record_event_if_new(self, event_id: str) -> bool:
        stmt = (
            insert(StripeEvent)
            .values(id=event_id)
            .on_conflict_do_nothing(index_elements=["id"])
            .returning(StripeEvent.id)
        )
        return self.db.scalar(stmt) is not None
