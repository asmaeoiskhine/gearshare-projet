"""Feature « Supprimer mon compte » : ce que les pages affichent, avec un faux backend."""
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FauxBackend, texte
from tests.test_mes_reservations import EMPRUNTS, HISTORIQUE, PRETS, VELO, emprunt, pret
from tests.test_page_objet import FORMULAIRE_AVIS, FORMULAIRE_RESERVATION, creneau
from tests.test_page_objet import VELO as OBJET

PARTI = "Utilisateur supprimé"
PLUS_PROPOSE = "Cet objet n'est plus proposé"
OBJET_RETIRE: dict[str, Any] = {
    **OBJET, "description": None, "retire": True, "owner": {"id": 1, "display_name": PARTI},
    "note_moyenne": 5.0, "nombre_avis": 1,
}
DATES = {"date_debut": "2026-10-01", "date_fin": "2026-10-05"}


# --- la page d'un objet retiré ----------------------------------------------------------------


@pytest.fixture
def objet_retire(faux_backend: FauxBackend) -> None:
    faux_backend.repond("GET", "/items/7", OBJET_RETIRE)
    faux_backend.repond(
        "GET", "/items/7/avis", [{"note": 5, "commentaire": "Parfait", "date_avis": "2026-09-10"}]
    )
    faux_backend.repond("GET", "/items/7/actions", {"peut_reserver": False})
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee")])


@pytest.mark.usefixtures("objet_retire")
@pytest.mark.parametrize("qui", ["visiteur", "connecte"])
def test_ac_03_2_la_page_d_un_objet_retire(request: pytest.FixtureRequest, qui: str) -> None:
    response = request.getfixturevalue(qui).get("/items/7")

    lu = texte(response.text)
    assert response.status_code == 200
    assert PLUS_PROPOSE in lu
    assert "Vélo de ville" in lu
    assert "5 / 5 — le 2026-09-10 Parfait" in lu
    assert f"Proposé par {PARTI}" in lu
    assert "/profils/" not in response.text
    assert FORMULAIRE_RESERVATION not in response.text
    for absent in ("description", "Disponible", "8.50", "Demander cet objet"):
        assert absent not in lu


def test_le_lien_depend_du_backend_et_pas_du_nom(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    actif = {**OBJET, "retire": False, "owner": {"id": 1, "display_name": PARTI}}
    faux_backend.repond("GET", "/items/7", actif)
    faux_backend.repond("GET", "/items/7/avis", [])

    html = visiteur.get("/items/7").text

    assert f'<a href="/profils/1">{PARTI}</a>' in html
    assert PLUS_PROPOSE not in texte(html)


@pytest.mark.usefixtures("objet_retire")
def test_ac_03_5_le_refus_s_affiche_sur_la_page_de_l_objet_retire(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("POST", "/reservations", {"detail": "Refus du backend"}, status=409)

    response = connecte.post("/items/7/reservations", data=DATES)

    assert response.status_code == 409
    assert "Refus du backend" in texte(response.text)
    assert FORMULAIRE_RESERVATION not in response.text


def test_ac_03_5_un_objet_efface_donne_la_page_introuvable(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("POST", "/reservations", {"detail": "Item 7 introuvable"}, status=404)

    response = connecte.post("/items/7/reservations", data=DATES)

    assert response.status_code == 404
    assert "Cette page n'existe pas ou plus." in texte(response.text)


def test_ac_03_6_un_visiteur_est_renvoye_a_la_connexion(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("POST", "/reservations", {"detail": "Identifiants invalides"}, status=401)

    response = visiteur.post("/items/7/reservations", data=DATES)

    assert response.status_code == 303
    assert response.headers["location"] == "/connexion"


def test_ac_03_7_la_page_de_profil_est_introuvable(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    for numero in (1, 999999):
        faux_backend.repond(
            "GET", f"/users/{numero}/profile", {"detail": f"Utilisateur {numero}"}, status=404
        )

    parti, inconnu = visiteur.get("/profils/1"), visiteur.get("/profils/999999")

    assert parti.status_code == inconnu.status_code == 404
    assert parti.text == inconnu.text


@pytest.mark.parametrize("page", [PRETS, EMPRUNTS, HISTORIQUE])
def test_ac_04_1_les_pages_de_reservations_affichent_le_nom_sans_lien(
    connecte: TestClient, faux_backend: FauxBackend, page: str
) -> None:
    faux_backend.repond(
        "GET", "/reservations/prets", [{"item": VELO, "prets": [pret(emprunteur=PARTI)]}]
    )
    faux_backend.repond("GET", "/reservations/emprunts", [emprunt(proprietaire=PARTI)])

    html = connecte.get(page).text

    assert f"<td>{PARTI}</td>" in html
    assert "2026-09-01" in html
    assert "/profils/" not in html


@pytest.mark.usefixtures("objet_retire")
def test_ac_04_7_le_formulaire_d_avis_reste_sur_un_objet_retire(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee", avis=True)])

    assert FORMULAIRE_AVIS in connecte.get("/items/7").text
