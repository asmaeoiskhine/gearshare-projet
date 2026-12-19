"""Page d'un objet : ce qu'elle affiche, avec un faux backend (voir conftest.py)."""
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import JETON, FauxBackend, lignes, texte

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


def creneau(
    numero: int = 1, statut: str = "en_cours", *,
    annuler: bool = False, cloturer: bool = False, avis: bool = False, **champs: Any,
) -> dict[str, Any]:
    return {
        "id": numero, "date_debut": "2026-09-01", "date_fin": "2026-09-05", "statut": statut,
        "peut_annuler": annuler, "peut_cloturer": cloturer, "peut_laisser_avis": avis, **champs,
    }


def page_avec(client: TestClient, faux_backend: FauxBackend, *creneaux: dict[str, Any]) -> str:
    faux_backend.repond("GET", "/items/7/creneaux", list(creneaux))
    response = client.get("/items/7")
    assert response.status_code == 200
    return response.text


BOUTON_ANNULER = '<button type="submit">Annuler</button>'
BOUTON_CLOTURER = '<button type="submit">Clôturer le prêt</button>'
FORMULAIRE_AVIS = 'action="/reservations/1/avis"'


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


# --- US-04 — Les créneaux, sans l'emprunteur ----------------------------------------------------


def test_ac_04_6_la_page_n_affiche_pas_l_emprunteur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    # Le backend n'envoie pas ce nom. Même s'il le faisait par erreur, la page ne le montre pas.
    html = page_avec(connecte, faux_backend, creneau(emprunteur="Bob", borrower_id=424242))

    assert lignes(html) == ["2026-09-01 2026-09-05 en cours"]
    assert "Bob" not in html
    assert "424242" not in html
    # Le jeton de l'utilisateur accompagne la demande.
    appel = next(a for a in faux_backend.appels if a.url.path == "/items/7/creneaux")
    assert appel.headers["Authorization"] == f"Bearer {JETON}"


def test_ac_04_7_la_page_du_proprietaire_sans_emprunteur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, creneau(annuler=True, cloturer=True, emprunteur="Bob"))

    assert "Bob" not in html


def test_ac_04_9_la_page_affiche_tous_les_creneaux_dans_l_ordre_recu(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, *[
        creneau(i, "terminee", date_debut=f"debut-{i}", date_fin=f"fin-{i}") for i in range(105, 0, -1)
    ])

    assert lignes(html) == [f"debut-{i} fin-{i} terminée" for i in range(105, 0, -1)]


# --- US-05 — Seulement les actions permises -----------------------------------------------------


def test_ac_05_1_les_deux_boutons(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau(annuler=True, cloturer=True))

    assert BOUTON_ANNULER in html
    assert BOUTON_CLOTURER in html


def test_ac_05_2_annuler_sans_cloturer(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau(annuler=True))

    assert BOUTON_ANNULER in html
    assert BOUTON_CLOTURER not in html


def test_ac_05_3_aucun_bouton_pour_un_tiers(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau())

    assert BOUTON_ANNULER not in html
    assert BOUTON_CLOTURER not in html


@pytest.mark.parametrize("statut", ["terminee", "annulee"])
def test_ac_05_4_aucun_bouton_terminee_ou_annulee(
    connecte: TestClient, faux_backend: FauxBackend, statut: str
) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut=statut))

    assert BOUTON_ANNULER not in html
    assert BOUTON_CLOTURER not in html


def test_ac_05_5_formulaire_et_phrase(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut="terminee", avis=True))

    assert FORMULAIRE_AVIS in html
    assert "Votre avis sera public, sans votre nom" in texte(html)


def test_ac_05_6_pas_de_formulaire_pour_les_autres(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut="terminee"))

    assert FORMULAIRE_AVIS not in html
    assert "Laisser un avis" not in html


def test_ac_05_7_formulaire_retire_apres_un_avis(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee")])
    refus = "Vous avez déjà laissé un avis sur ce prêt"
    faux_backend.repond("POST", "/reservations/1/avis", {"detail": refus}, status=409)

    # Un second envoi (bouton Précédent du navigateur) : refusé, et plus de formulaire.
    response = connecte.post("/reservations/1/avis", data={"item_id": 7, "note": "1"})

    assert response.status_code == 409
    assert refus in texte(response.text)
    assert FORMULAIRE_AVIS not in response.text


def test_ac_05_9_la_page_affiche_l_erreur_et_la_saisie(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee", avis=True)])
    erreur = {"type": "less_than_equal", "loc": ["body", "note"], "msg": "trop grand", "ctx": {"le": 5}}
    faux_backend.repond("POST", "/reservations/1/avis", {"detail": [erreur]}, status=422)

    response = connecte.post(
        "/reservations/1/avis", data={"item_id": 7, "note": "6", "commentaire": "Très bien"}
    )

    assert response.status_code == 422
    assert "note : trop grand" in texte(response.text)
    assert 'value="6"' in response.text
    assert ">Très bien</textarea>" in response.text


def test_les_cinq_libelles_de_statut(connecte: TestClient, faux_backend: FauxBackend) -> None:
    codes = ["a_venir", "en_cours", "a_cloturer", "terminee", "annulee"]
    html = page_avec(connecte, faux_backend, *[creneau(i, code) for i, code in enumerate(codes)])

    assert [ligne.removeprefix("2026-09-01 2026-09-05 ") for ligne in lignes(html)] == [
        "à venir", "en cours", "à clôturer", "terminée", "annulée",
    ]


@pytest.mark.parametrize("statut", ["annulee", "terminee"])
def test_message_reservation_deja_cloturee_ou_annulee(
    connecte: TestClient, faux_backend: FauxBackend, statut: str
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee")])
    faux_backend.repond("PATCH", "/reservations/1", {"detail": "refus"}, status=409)

    redirection = connecte.post("/reservations/1", data={"item_id": 7, "statut": statut})
    page = connecte.get(redirection.headers["location"])

    assert "Cette réservation est déjà clôturée ou annulée." in texte(page.text)


# --- US-06 — Les avis ---------------------------------------------------------------------------


def test_ac_06_6_le_tableau_des_creneaux_n_a_pas_de_colonne_avis(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    # Même si le backend joignait l'avis par erreur, le tableau ne le montre pas.
    html = page_avec(
        connecte, faux_backend, creneau(statut="terminee", avis_laisse={"note": 5}, note=5)
    )

    assert "<th>Avis</th>" not in html
    assert lignes(html) == ["2026-09-01 2026-09-05 terminée"]
