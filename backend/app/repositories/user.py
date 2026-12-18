from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    """Accès aux données des utilisateurs. Aucune règle métier, aucun commit()."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalars(select(User).where(User.email == email)).first()

    def add(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def update(self, user: User, *, couper_sessions: bool = False, **valeurs: Any) -> User:
        # Les attributs changent DANS le savepoint : begin_nested() envoie d'abord les
        # modifications en attente, une erreur annulerait alors toute la transaction.
        with self.db.begin_nested():
            for champ, valeur in valeurs.items():
                setattr(user, champ, valeur)
            user.profile_updated_at = func.now()
            if couper_sessions:
                # Calculé par la base : deux changements simultanés donnent deux versions.
                user.token_version = User.token_version + 1
            self.db.flush()
        self.db.refresh(user)
        return user
