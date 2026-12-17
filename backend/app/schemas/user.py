from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # OWASP : la longueur compte plus que les règles de composition.
    # max_length : une entrée sans borne peut être gonflée à volonté.
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    display_name: str
    # pas de password_hash ici, jamais


class OwnerRead(BaseModel):
    """Le propriétaire tel qu'il apparaît dans un item.

    Volontairement limité : ni email ni password_hash. On n'expose jamais un
    utilisateur complet dans la représentation d'une autre ressource.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    display_name: str


class TokenRead(BaseModel):
    access_token: str
    token_type: str
    expires_in: int  # durée de validité, en secondes
