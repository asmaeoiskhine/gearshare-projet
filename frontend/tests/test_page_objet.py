"""Page d'un objet : ce qu'elle affiche, avec un faux backend (voir conftest.py)."""
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FauxBackend, texte

VELO: dict[str, Any] = {
    "id": 7,
    "owner_id": 1,
    "titre": "Vélo de ville",
    "description": "Trois vitesses",
    "tarif_jour": "8.50",
    "disponible": True,
    "created_at": "2026-08-01T10:00:00Z",
    "owner": {"id": 1, "display_name": "Alice"},
    "note_moyenne": None,
    "nombre_avis": 0,
}


@pytest.fixture(autouse=True)
def velo(faux_backend: FauxBackend) -> None:
    faux_backend.repond("GET", "/items/7", VELO)


def test_ac_04_8_un_visiteur_voit_l_objet_sans_creneau(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    response = visiteur.get("/items/7")

    assert response.status_code == 200
    assert "Vélo de ville" in texte(response.text)
    assert "<table" not in response.text
    # Le frontend ne demande même pas les créneaux.
    assert not [c for c in faux_backend.chemins() if "reservations" in c or "creneaux" in c]
