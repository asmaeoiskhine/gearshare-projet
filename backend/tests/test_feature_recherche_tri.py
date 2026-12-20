"""Feature « Rechercher et trier les annonces » : docs/features/recherche-tri/."""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Item, User

# created_at vaut now() de la transaction : sans date explicite, tous les objets d'un test ont
# la même. Un test qui porte sur la date la fixe donc lui-même.
HIER = datetime(2026, 9, 2, 12, tzinfo=timezone.utc)
AUJOURD_HUI = datetime(2026, 9, 3, 12, tzinfo=timezone.utc)


def creer(
    db: Session, proprietaire: User, titre: str, prix: str = "5.00", **champs: Any
) -> Item:
    item = Item(owner_id=proprietaire.id, titre=titre, tarif_jour=Decimal(prix), **champs)
    db.add(item)
    db.flush()
    return item


def titres(client: TestClient, **params: Any) -> list[str]:
    response = client.get("/items", params=params)
    assert response.status_code == 200
    return [item["titre"] for item in response.json()]


# --- L'ordre par défaut ------------------------------------------------------------------------


def test_ac_02_10_le_plus_recent_d_abord_par_defaut(
    client: TestClient, db: Session, alice: User
) -> None:
    # Le plus récent est créé en premier : il a le plus petit id.
    creer(db, alice, "Publié aujourd'hui", created_at=AUJOURD_HUI)
    creer(db, alice, "Publié hier", created_at=HIER)

    assert titres(client) == ["Publié aujourd'hui", "Publié hier"]


def test_ac_02_15_un_objet_disponible_passe_avant_un_indisponible_plus_recent(
    client: TestClient, db: Session, alice: User
) -> None:
    creer(db, alice, "Disponible", created_at=HIER)
    creer(db, alice, "Indisponible", created_at=AUJOURD_HUI, disponible=False)

    assert titres(client) == ["Disponible", "Indisponible"]


def test_ac_03_1_et_03_2_vingt_et_un_objets_sur_deux_pages(
    client: TestClient, db: Session, alice: User
) -> None:
    attendus = [creer(db, alice, f"Objet {i}").titre for i in range(21)][::-1]

    # La page demande un objet de plus qu'elle n'en affiche, pour savoir s'il y a une suite.
    assert titres(client, limit=21) == attendus
    assert titres(client, skip=20, limit=21) == attendus[20:]
