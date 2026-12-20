from datetime import date

from pydantic import BaseModel, ConfigDict


class AvisProfilRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: int
    item_titre: str
    note: int
    commentaire: str | None
    date_avis: date


class ProfilPublicRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
    establishment: str | None
    avis: list[AvisProfilRead]
