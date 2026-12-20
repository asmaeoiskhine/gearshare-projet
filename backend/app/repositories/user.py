from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import EmailDejaUtilise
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

    def verrouiller(self, user: User, *, partage: bool = False) -> None:
        """Relit l'utilisateur (SELECT ... FOR UPDATE) et bloque les autres modifications
        de son compte jusqu'à la fin de la transaction.

        partage=True (FOR SHARE) : plusieurs requêtes du même utilisateur peuvent avancer
        ensemble, mais son compte ne peut pas changer pendant ce temps."""
        self.db.refresh(user, with_for_update={"read": partage})

    def anonymiser(self, user: User, *, nom: str) -> None:
        """Efface les données personnelles et coupe toutes les sessions. La ligne reste, pour
        l'historique des autres. profile_updated_at ne change pas : ce n'est pas une
        modification du profil."""
        user.display_name = nom
        user.email = None
        user.password_hash = None
        user.establishment = None
        user.deleted_at = func.now()
        user.token_version = User.token_version + 1
        self.db.flush()
        self.db.refresh(user)

    def update(self, user: User, *, couper_sessions: bool = False, **valeurs: Any) -> User:
        # Les attributs changent DANS le savepoint : begin_nested() envoie d'abord les
        # modifications en attente, une erreur annulerait alors toute la transaction.
        try:
            with self.db.begin_nested():
                for champ, valeur in valeurs.items():
                    setattr(user, champ, valeur)
                user.profile_updated_at = func.now()
                if couper_sessions:
                    # Calculé par la base : deux changements simultanés donnent deux versions.
                    user.token_version = User.token_version + 1
                self.db.flush()
        except IntegrityError as exc:
            # Deux demandes simultanées ont toutes les deux passé la vérification du service.
            if "uq_users_email" in str(exc.orig):
                raise EmailDejaUtilise("Un compte existe déjà avec cet email") from exc
            raise
        self.db.refresh(user)
        return user
