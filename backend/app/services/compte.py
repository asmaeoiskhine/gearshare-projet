from app.core.exceptions import AccesRefuse, ConflitMetier
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.repositories.user import UserRepository


class CompteService:
    """Ce qu'un utilisateur connecté peut changer sur son propre compte."""

    def __init__(self, users: UserRepository) -> None:
        self.users = users

    def changer_mot_de_passe(self, user: User, *, actuel: str, nouveau: str) -> None:
        self._verifier_mot_de_passe(user, actuel)
        if nouveau == actuel:
            raise ConflitMetier(
                "Le nouveau mot de passe doit être différent du mot de passe actuel"
            )
        self.users.update(user, couper_sessions=True, password_hash=hash_password(nouveau))

    @staticmethod
    def _verifier_mot_de_passe(user: User, actuel: str) -> None:
        if not verify_password(actuel, user.password_hash):
            raise AccesRefuse("Le mot de passe actuel est incorrect")
