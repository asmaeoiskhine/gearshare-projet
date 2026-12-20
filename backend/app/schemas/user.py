from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    # OWASP : la longueur compte plus que les règles de composition.
    # max_length : une entrée sans borne peut être gonflée à volonté.
    password: str = Field(min_length=12, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)


class PasswordUpdate(BaseModel):
    """Pas d'identifiant d'utilisateur : on ne change que son propre compte (jeton)."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
    new_password_confirmation: str

    @model_validator(mode="after")
    def validate_confirmation(self) -> "PasswordUpdate":
        if self.new_password != self.new_password_confirmation:
            raise ValueError("Les deux saisies du nouveau mot de passe sont différentes")
        return self


class EmailUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    current_password: str = Field(min_length=1, max_length=128)


class DisplayNameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Les espaces autour sont retirés avant le contrôle de longueur.
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)
    ]

    @field_validator("display_name")
    @classmethod
    def validate_sans_nul(cls, value: str) -> str:
        if "\x00" in value:  # PostgreSQL ne sait pas le stocker dans un texte
            raise ValueError("Le nom contient un caractère interdit")
        return value


class EstablishmentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    establishment: Annotated[
        str | None, StringConstraints(strip_whitespace=True, max_length=120)
    ]

    @field_validator("establishment")
    @classmethod
    def validate_establishment(cls, value: str | None) -> str | None:
        if value == "":
            return None
        if value is not None and "\x00" in value:
            raise ValueError("L'établissement contient un caractère interdit")
        return value


class AccountDelete(BaseModel):
    """Pas d'identifiant d'utilisateur : on ne supprime que son propre compte (jeton)."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    confirmation: StrictBool

    @field_validator("confirmation")
    @classmethod
    def validate_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Cochez la case « Je comprends que c'est définitif »")
        return value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    display_name: str
    establishment: str | None = None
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
