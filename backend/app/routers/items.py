from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response
from pydantic import StringConstraints

from app.api.deps import Aujourdhui, CurrentUser, CurrentUserEcriture, DbSession
from app.models.item import Item
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.routers.avis import AvisServiceDep
from app.routers.reservations import ReservationServiceDep
from app.schemas.avis import AvisPublicRead
from app.schemas.item import ItemActionsRead, ItemCreate, ItemRead, ItemReplace, ItemUpdate, Tri
from app.schemas.reservation import CreneauRead
from app.services.avis import AvisPublic
from app.services.item import ItemService
from app.services.reservation import Creneau

router = APIRouter(prefix="/items", tags=["items"])


def get_item_service(db: DbSession) -> ItemService:
    return ItemService(ItemRepository(db), ReservationRepository(db))


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
ItemId = Annotated[int, Path(ge=1)]
# Les espaces autour sont retirés avant le contrôle de longueur.
Recherche = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


@router.get("", response_model=list[ItemRead])
def list_items(
    service: ItemServiceDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    q: Recherche | None = None,
    disponible: bool | None = None,
    tri: Tri | None = None,
) -> list[Item]:
    return service.lister(skip=skip, limit=limit, q=q, disponible=disponible, tri=tri)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: ItemId, service: ItemServiceDep) -> Item:
    return service.get(item_id)


@router.get("/{item_id}/creneaux", response_model=list[CreneauRead])
def list_creneaux(
    item_id: ItemId,
    current_user: CurrentUser,
    aujourdhui: Aujourdhui,
    service: ReservationServiceDep,
) -> list[Creneau]:
    return service.creneaux(item_id, current_user_id=current_user.id, aujourdhui=aujourdhui)


@router.get("/{item_id}/actions", response_model=ItemActionsRead)
def get_actions(
    item_id: ItemId, current_user: CurrentUser, service: ReservationServiceDep
) -> ItemActionsRead:
    # À part de GET /items/{id}, qui est public et ne sait pas qui le demande.
    return ItemActionsRead(
        peut_reserver=service.peut_reserver(item_id, current_user_id=current_user.id)
    )


@router.get("/{item_id}/avis", response_model=list[AvisPublicRead])
def list_avis(item_id: ItemId, service: AvisServiceDep) -> list[AvisPublic]:
    # Pas de CurrentUser : les avis sont publics.
    return service.lister_publics(item_id)


@router.post("", response_model=ItemRead, status_code=201)
def create_item(
    payload: ItemCreate, current_user: CurrentUserEcriture, service: ItemServiceDep
) -> Item:
    return service.creer(payload.model_dump(), owner_id=current_user.id)


@router.put("/{item_id}", response_model=ItemRead)
def replace_item(
    item_id: ItemId, payload: ItemReplace, current_user: CurrentUserEcriture, service: ItemServiceDep
) -> Item:
    return service.modifier(item_id, payload.model_dump(), current_user_id=current_user.id)


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(
    item_id: ItemId, payload: ItemUpdate, current_user: CurrentUserEcriture, service: ItemServiceDep
) -> Item:
    return service.modifier(
        item_id, payload.model_dump(exclude_unset=True), current_user_id=current_user.id
    )


@router.delete("/{item_id}", status_code=204, response_class=Response)
def delete_item(
    item_id: ItemId, current_user: CurrentUserEcriture, service: ItemServiceDep
) -> None:
    service.supprimer(item_id, current_user_id=current_user.id)
