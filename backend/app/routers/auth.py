from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import Aujourdhui, CurrentUser, DbSession
from app.core.config import settings
from app.core.security import create_access_token
from app.models.user import User
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.repositories.user import UserRepository
from app.schemas.reservation import SuppressionRefusee
from app.schemas.user import (
    AccountDelete,
    DisplayNameUpdate,
    EmailUpdate,
    EstablishmentUpdate,
    PasswordUpdate,
    TokenRead,
    UserCreate,
    UserRead,
)
from app.services.auth import AuthService
from app.services.compte import CompteService
from app.services.suppression_compte import SuppressionCompteService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(db: DbSession) -> AuthService:
    return AuthService(UserRepository(db))


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_compte_service(db: DbSession) -> CompteService:
    return CompteService(UserRepository(db))


CompteServiceDep = Annotated[CompteService, Depends(get_compte_service)]


def get_suppression_service(db: DbSession, compte: CompteServiceDep) -> SuppressionCompteService:
    return SuppressionCompteService(
        compte, UserRepository(db), ItemRepository(db), ReservationRepository(db)
    )


SuppressionServiceDep = Annotated[SuppressionCompteService, Depends(get_suppression_service)]


@router.post("/register", response_model=UserRead, status_code=201)
def register(payload: UserCreate, service: AuthServiceDep) -> User:
    return service.register(
        email=payload.email, password=payload.password, display_name=payload.display_name
    )


@router.post("/login", response_model=TokenRead)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: AuthServiceDep,
) -> TokenRead:
    # Convention OAuth2 : le champ s'appelle "username", mais il transporte l'email.
    user = service.authenticate(email=form.username, password=form.password)
    if user is None:
        # Même message pour un email inconnu et un mauvais mot de passe :
        # pas d'oracle pour énumérer les comptes.
        raise HTTPException(
            status_code=401,
            detail="Email ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenRead(
        access_token=create_access_token(user.id, user.token_version),
        token_type="bearer",
        expires_in=settings.jwt_expire_minutes * 60,
    )


@router.get("/me", response_model=UserRead)
def me(current_user: CurrentUser) -> User:
    return current_user


@router.put("/me/password", status_code=204)
def change_password(
    payload: PasswordUpdate, current_user: CurrentUser, service: CompteServiceDep
) -> None:
    service.changer_mot_de_passe(
        current_user, actuel=payload.current_password, nouveau=payload.new_password
    )


@router.put("/me/email", response_model=UserRead)
def change_email(
    payload: EmailUpdate, current_user: CurrentUser, service: CompteServiceDep
) -> User:
    return service.changer_email(
        current_user, email=payload.email, mot_de_passe=payload.current_password
    )


@router.put("/me/display-name", response_model=UserRead)
def change_display_name(
    payload: DisplayNameUpdate, current_user: CurrentUser, service: CompteServiceDep
) -> User:
    return service.changer_nom(current_user, nom=payload.display_name)


@router.put("/me/establishment", response_model=UserRead)
def change_establishment(
    payload: EstablishmentUpdate, current_user: CurrentUser, service: CompteServiceDep
) -> User:
    return service.changer_etablissement(
        current_user, establishment=payload.establishment
    )


@router.delete("/me", status_code=204, responses={409: {"model": SuppressionRefusee}})
def delete_account(
    payload: AccountDelete,
    current_user: CurrentUser,  # pas CurrentUserEcriture : le service prend le compte FOR UPDATE
    aujourdhui: Aujourdhui,
    service: SuppressionServiceDep,
) -> None:
    service.supprimer(
        current_user, mot_de_passe=payload.current_password, aujourdhui=aujourdhui
    )
