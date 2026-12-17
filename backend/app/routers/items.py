from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.deps import DbSession
from app.models.item import Item
from app.repositories.item import ItemRepository
from app.repositories.user import UserRepository
from app.schemas.item import ItemCreate, ItemRead, ItemReplace, ItemUpdate
from app.services.item import ItemService

router = APIRouter(prefix="/items", tags=["items"])


def get_item_service(db: DbSession) -> ItemService:
    return ItemService(ItemRepository(db), UserRepository(db))


ItemServiceDep = Annotated[ItemService, Depends(get_item_service)]
ItemId = Annotated[int, Path(ge=1)]


@router.get("", response_model=list[ItemRead])
def list_items(
    service: ItemServiceDep,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    q: str | None = None,
    disponible: bool | None = None,
) -> list[Item]:
    return service.lister(skip=skip, limit=limit, q=q, disponible=disponible)


@router.get("/{item_id}", response_model=ItemRead)
def get_item(item_id: ItemId, service: ItemServiceDep) -> Item:
    return service.get(item_id)


@router.post("", response_model=ItemRead, status_code=201)
def create_item(payload: ItemCreate, service: ItemServiceDep) -> Item:
    return service.creer(payload.model_dump())


@router.put("/{item_id}", response_model=ItemRead)
def replace_item(item_id: ItemId, payload: ItemReplace, service: ItemServiceDep) -> Item:
    return service.modifier(item_id, payload.model_dump())


@router.patch("/{item_id}", response_model=ItemRead)
def update_item(item_id: ItemId, payload: ItemUpdate, service: ItemServiceDep) -> Item:
    return service.modifier(item_id, payload.model_dump(exclude_unset=True))


@router.delete("/{item_id}", status_code=204, response_class=Response)
def delete_item(item_id: ItemId, service: ItemServiceDep) -> None:
    service.supprimer(item_id)
