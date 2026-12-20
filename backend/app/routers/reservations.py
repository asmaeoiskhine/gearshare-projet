from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import (
    Aujourdhui,
    CurrentUser,
    CurrentUserEcriture,
    DbSession,
    get_current_user,
)
from app.models.reservation import Reservation
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.schemas.reservation import (
    EmpruntRead,
    PretsParItemRead,
    ReservationCreate,
    ReservationRead,
    ReservationStatutUpdate,
)
from app.services.reservation import Emprunt, PretsParItem, ReservationService

# Toutes les routes /reservations demandent d'être connecté.
router = APIRouter(
    prefix="/reservations", tags=["reservations"], dependencies=[Depends(get_current_user)]
)


def get_reservation_service(db: DbSession) -> ReservationService:
    return ReservationService(ReservationRepository(db), ItemRepository(db))


ReservationServiceDep = Annotated[ReservationService, Depends(get_reservation_service)]
ReservationId = Annotated[int, Path(ge=1)]


@router.post("", response_model=ReservationRead, status_code=201)
def create_reservation(
    payload: ReservationCreate, current_user: CurrentUserEcriture, service: ReservationServiceDep
) -> Reservation:
    return service.creer(
        item_id=payload.item_id,
        borrower_id=current_user.id,  # l'emprunteur vient du jeton
        debut=payload.date_debut,
        fin=payload.date_fin,
    )


@router.get("", response_model=list[ReservationRead])
def list_reservations(
    current_user: CurrentUser,
    service: ReservationServiceDep,
    item_id: int | None = Query(default=None, ge=1),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[Reservation]:
    return service.lister(current_user_id=current_user.id, item_id=item_id, skip=skip, limit=limit)


# /prets et /emprunts sont à déclarer AVANT /{reservation_id} : sinon FastAPI essaie de lire
# « prets » comme un entier et répond 422.
@router.get("/prets", response_model=list[PretsParItemRead])
def mes_prets(
    current_user: CurrentUser, aujourdhui: Aujourdhui, service: ReservationServiceDep
) -> list[PretsParItem]:
    return service.mes_prets(current_user_id=current_user.id, aujourdhui=aujourdhui)


@router.get("/emprunts", response_model=list[EmpruntRead])
def mes_emprunts(
    current_user: CurrentUser, aujourdhui: Aujourdhui, service: ReservationServiceDep
) -> list[Emprunt]:
    return service.mes_emprunts(current_user_id=current_user.id, aujourdhui=aujourdhui)


@router.get("/{reservation_id}", response_model=ReservationRead)
def get_reservation(
    reservation_id: ReservationId, current_user: CurrentUser, service: ReservationServiceDep
) -> Reservation:
    return service.consulter(reservation_id, current_user_id=current_user.id)


@router.patch("/{reservation_id}", response_model=ReservationRead)
def update_reservation(
    reservation_id: ReservationId,
    payload: ReservationStatutUpdate,
    current_user: CurrentUser,
    aujourdhui: Aujourdhui,
    service: ReservationServiceDep,
) -> Reservation:
    # Le schéma borne les statuts ; le service contrôle les transitions et les droits.
    return service.changer_statut(
        reservation_id, payload.statut, current_user_id=current_user.id, aujourdhui=aujourdhui
    )
