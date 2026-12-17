from pydantic import BaseModel, ConfigDict


class OwnerRead(BaseModel):
    """Le propriétaire tel qu'il apparaît dans un item.

    Volontairement limité : ni email ni password_hash. On n'expose jamais un
    utilisateur complet dans la représentation d'une autre ressource.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str
