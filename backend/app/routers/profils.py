from typing import Annotated

from fastapi import APIRouter, Depends, Path

from app.api.deps import DbSession
from app.repositories.avis import AvisRepository
from app.repositories.user import UserRepository
from app.schemas.profil import ProfilPublicRead
from app.services.profil import ProfilPublic, ProfilService

router = APIRouter(prefix="/users", tags=["profiles"])


def get_profil_service(db: DbSession) -> ProfilService:
    return ProfilService(UserRepository(db), AvisRepository(db))


ProfilServiceDep = Annotated[ProfilService, Depends(get_profil_service)]


@router.get("/{user_id}/profile", response_model=ProfilPublicRead)
def get_public_profile(
    user_id: Annotated[int, Path(ge=1)], service: ProfilServiceDep
) -> ProfilPublic:
    return service.consulter(user_id)
