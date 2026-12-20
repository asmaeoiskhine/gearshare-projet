from collections.abc import Generator
from datetime import date
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.horloge import get_aujourdhui
from app.core.security import decode_access_token
from app.db.session import SessionLocal
from app.models.user import User
from app.repositories.user import UserRepository


def get_db() -> Generator[Session, None, None]:
    """Une session par requête HTTP, et une transaction par requête.

    - tout s'est bien passé : commit ;
    - une exception a été levée (dans la route ou un service) : rollback,
      rien n'est écrit en base ;
    - dans tous les cas : la session est fermée.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DbSession = Annotated[Session, Depends(get_db)]
Aujourdhui = Annotated[date, Depends(get_aujourdhui)]  # la date du jour à Paris


# --- authentification (séance 5) -------------------------------------------------

# auto_error=False : sans jeton, on renvoie NOTRE 401 (même message que les autres cas)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login", auto_error=False)

CREDENTIALS_EXCEPTION = HTTPException(
    status_code=401,
    detail="Identifiants invalides",
    headers={"WWW-Authenticate": "Bearer"},
)


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: DbSession,
) -> User:
    """Le même 401 quelle que soit la cause : pas de jeton, jeton malformé,
    signature fausse, jeton expiré, utilisateur disparu, session coupée."""
    if not token:
        raise CREDENTIALS_EXCEPTION
    try:
        user_id, token_version = decode_access_token(token)
    except (jwt.PyJWTError, KeyError, ValueError):
        raise CREDENTIALS_EXCEPTION from None

    # On relit l'utilisateur en base : un compte supprimé ne doit plus passer.
    user = UserRepository(db).get(user_id)
    # Version dépassée : le mot de passe a changé depuis, la session est coupée.
    # Compte supprimé : la ligne reste (anonymisée), mais elle ne donne plus aucun accès.
    if user is None or user.supprime or user.token_version != token_version:
        raise CREDENTIALS_EXCEPTION
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_user_ecriture(user: CurrentUser, db: DbSession) -> User:
    """Comme get_current_user, et le compte ne peut pas être supprimé pendant la requête.

    À ne pas utiliser si la route prend ensuite le compte en FOR UPDATE (CompteService) : deux
    requêtes simultanées du même utilisateur se bloqueraient l'une l'autre."""
    version = user.token_version
    UserRepository(db).verrouiller(user, partage=True)
    if user.supprime or user.token_version != version:
        raise CREDENTIALS_EXCEPTION
    return user


CurrentUserEcriture = Annotated[User, Depends(get_current_user_ecriture)]
