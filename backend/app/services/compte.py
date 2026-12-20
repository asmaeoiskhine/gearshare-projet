from app.core.exceptions import AccesRefuse, CompteSupprime, ConflitMetier, EmailDejaUtilise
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

    def changer_email(self, user: User, *, email: str, mot_de_passe: str) -> User:
        # Le mot de passe d'abord : sans lui, on n'apprend pas si une adresse est prise.
        self._verifier_mot_de_passe(user, mot_de_passe)
        email = email.lower()
        if email == user.email:
            return user  # rien à écrire, donc pas de date de modification
        if self.users.get_by_email(email):
            raise EmailDejaUtilise("Un compte existe déjà avec cet email")
        return self.users.update(user, email=email)

    def changer_nom(self, user: User, *, nom: str) -> User:
        self._verrouiller(user)
        if nom == user.display_name:
            return user  # rien à écrire, donc pas de date de modification
        return self.users.update(user, display_name=nom)

    def changer_etablissement(self, user: User, *, establishment: str | None) -> User:
        self._verrouiller(user)
        if establishment == user.establishment:
            return user
        return self.users.update(user, establishment=establishment)

    def _verifier_mot_de_passe(self, user: User, actuel: str) -> None:
        # Verrouiller d'abord : sinon, une demande déjà en cours avec l'ancien mot de passe
        # aboutirait après que le titulaire l'a changé.
        self._verrouiller(user)
        if not verify_password(actuel, user.password_hash):
            raise AccesRefuse("Le mot de passe actuel est incorrect")

    def _verrouiller(self, user: User) -> None:
        # Le compte a pu être supprimé depuis la vérification du jeton : sans cette relecture,
        # la modification remettrait des données personnelles sur un compte anonymisé.
        self.users.verrouiller(user)
        if user.supprime:
            raise CompteSupprime()
