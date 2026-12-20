import json

from fastapi.testclient import TestClient

from tests.conftest import JETON, FauxBackend, texte

PROFIL = {
    "id": 3,
    "display_name": "Alice",
    "establishment": "ESIEE Paris",
    "avis": [
        {
            "item_id": 7,
            "item_titre": "Vélo",
            "note": 5,
            "commentaire": "Parfait",
            "date_avis": "2026-09-10",
        }
    ],
}
COMPTE = {
    "id": 3,
    "email": "alice@esiee.fr",
    "display_name": "Alice",
    "establishment": "ESIEE Paris",
}


def test_le_profil_public_affiche_etablissement_et_avis_sans_auteur(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/users/3/profile", PROFIL)

    response = visiteur.get("/profils/3")

    assert response.status_code == 200
    assert "Alice" in texte(response.text)
    assert "ESIEE Paris" in texte(response.text)
    assert "Vélo 5 / 5 — le 2026-09-10 Parfait" in texte(response.text)
    assert '<a href="/items/7">Vélo</a>' in response.text
    assert "alice@esiee.fr" not in response.text
    assert faux_backend.chemins() == ["/users/3/profile"]


def test_les_commentaires_d_avis_sont_echappes_dans_le_profil(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    profil = {**PROFIL, "avis": [{**PROFIL["avis"][0], "commentaire": "<script>alert(1)</script>"}]}
    faux_backend.repond("GET", "/users/3/profile", profil)

    response = visiteur.get("/profils/3")

    assert "<script>" not in response.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in response.text


def test_la_page_d_objet_lie_au_profil_du_preteur(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    objet = {
        "id": 7,
        "owner_id": 3,
        "titre": "Vélo",
        "description": None,
        "tarif_jour": "5.00",
        "disponible": True,
        "created_at": "2026-09-01T10:00:00Z",
        "owner": {"id": 3, "display_name": "Alice"},
        "note_moyenne": None,
        "nombre_avis": 0,
    }
    faux_backend.repond("GET", "/items/7", objet)
    faux_backend.repond("GET", "/items/7/avis", [])

    response = visiteur.get("/items/7")

    assert response.status_code == 200
    assert '<a href="/profils/3">Alice</a>' in response.text


def test_le_compte_lie_au_profil_public_et_edite_l_etablissement(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/auth/me", COMPTE)

    page = connecte.get("/compte")

    assert page.status_code == 200
    assert 'href="/profils/3"' in page.text
    assert 'action="/compte/etablissement"' in page.text
    assert 'value="ESIEE Paris"' in page.text

    faux_backend.repond("PUT", "/auth/me/establishment", COMPTE)
    response = connecte.post("/compte/etablissement", data={"establishment": "  ESIEE Paris  "})

    assert response.status_code == 303
    assert response.headers["location"] == "/compte?etablissement=ok"
    appel = faux_backend.appels[-1]
    assert appel.headers["Authorization"] == f"Bearer {JETON}"
    assert json.loads(appel.content) == {"establishment": "ESIEE Paris"}


def test_un_etablissement_vide_est_presentable_sur_le_profil(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    profil = {**PROFIL, "establishment": None, "avis": []}
    faux_backend.repond("GET", "/users/3/profile", profil)

    response = visiteur.get("/profils/3")

    assert response.status_code == 200
    assert "Non renseigné" in texte(response.text)
    assert "Ce membre n'a pas encore reçu d'avis." in texte(response.text)
