from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Convention de nommage : les contraintes ont les mêmes noms qu'en séance 3
# (pk_users, uq_users_email, ck_items_tarif_positif...). Les clés étrangères
# portent un nom explicite dans chaque modèle.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
