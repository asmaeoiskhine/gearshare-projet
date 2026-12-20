from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.deps import CurrentUserEcriture, DbSession
from app.models.avis import Avis
from app.repositories.avis import AvisRepository
from app.repositories.item import ItemRepository
from app.repositories.reservation import ReservationRepository
from app.schemas.avis import AvisCreate, AvisRead
from app.services.avis import AvisService

# L'avis est une sous-ressource de la réservation (un seul avis par réservation).
router = APIRouter(prefix="/reservations/{reservation_id}/avis", tags=["avis"])


def get_avis_service(db: DbSession) -> AvisService:
    return AvisService(AvisRepository(db), ReservationRepository(db), ItemRepository(db))


AvisServiceDep = Annotated[AvisService, Depends(get_avis_service)]


@router.post("", response_model=AvisRead, status_code=201)
def laisser_avis(
    reservation_id: Annotated[int, Path(ge=1)],
    payload: AvisCreate,
    current_user: CurrentUserEcriture,
    service: AvisServiceDep,
) -> Avis:
    return service.laisser_avis(
        reservation_id,
        note=payload.note,
        commentaire=payload.commentaire,
        current_user_id=current_user.id,  # l'auteur vient du jeton
    )
