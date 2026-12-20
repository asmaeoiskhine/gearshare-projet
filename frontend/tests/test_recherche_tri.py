"""Feature « Rechercher et trier les annonces » : docs/features/recherche-tri/."""
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FauxBackend, texte

AUCUN_RESULTAT = "Aucun résultat pour"
CATALOGUE_VIDE = "Le catalogue commence ici"


def annonce(numero: int = 1, **champs: Any) -> dict[str, Any]:
    return {
        "id": numero, "titre": f"Objet {numero}", "owner": {"id": 1, "display_name": "Alice"},
        "tarif_jour": "5.00", "disponible": True, "note_moyenne": None, "nombre_avis": 0, **champs,
    }


def parametres(backend: FauxBackend) -> dict[str, str]:
    """Ce que la page a envoyé au backend lors du dernier appel."""
    return dict(backend.appels[-1].url.params)


def titres(html: str) -> list[str]:
    return [texte(t) for t in re.findall(r"<h2><a [^>]*>(.*?)</a></h2>", html, re.S)]


def champ_recherche(html: str) -> str:
    [balise] = re.findall(r'<input type="search"[^>]*>', html)
    return balise


# --- US-01 — Rechercher un objet par mot clé ---------------------------------------------------


def test_ac_01_1_le_champ_transmet_la_recherche(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [annonce(titre="Vélo de ville")])

    page = visiteur.get("/items", params={"q": "vélo"})

    assert page.status_code == 200
    assert parametres(faux_backend)["q"] == "vélo"
    assert titres(page.text) == ["Vélo de ville"]
    assert 'name="q"' in champ_recherche(page.text)
    assert 'value="vélo"' in champ_recherche(page.text)


@pytest.mark.parametrize("q", ["", "   "])
def test_ac_01_8_une_recherche_vide_affiche_tout_sans_erreur(
    visiteur: TestClient, faux_backend: FauxBackend, q: str
) -> None:
    faux_backend.repond("GET", "/items", [annonce(1), annonce(2)])

    page = visiteur.get("/items", params={"q": q})

    assert page.status_code == 200
    assert "q" not in parametres(faux_backend)
    assert titres(page.text) == ["Objet 1", "Objet 2"]
    assert 'role="alert"' not in page.text


def test_ac_01_9_message_sans_resultat_et_lien_vers_tout(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items", params={"q": "trottinette"})

    assert page.status_code == 200
    assert "Aucun résultat pour « trottinette »" in texte(page.text)
    assert '<a class="button" href="/items">Voir toutes les annonces</a>' in page.text
    assert CATALOGUE_VIDE not in page.text


def test_ac_01_10_message_avec_la_limite_et_saisie_conservee(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", {"detail": [{"loc": ["query", "q"], "msg": "x"}]}, 422)

    page = visiteur.get("/items", params={"q": "a" * 121})

    assert page.status_code == 422
    assert "trop longue : 120 caractères au maximum" in texte(page.text)
    assert f'value="{"a" * 121}"' in champ_recherche(page.text)
    assert "maxlength" not in champ_recherche(page.text)
    assert titres(page.text) == []
    assert AUCUN_RESULTAT not in page.text and CATALOGUE_VIDE not in page.text


def test_ac_01_12_meme_page_pour_un_visiteur_et_un_connecte(
    visiteur: TestClient, connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [annonce(1), annonce(2)])

    contenus = [
        navigateur.get("/items", params={"q": "objet"}).text.split("<main")[1]
        for navigateur in (visiteur, connecte)
    ]

    assert contenus[0] == contenus[1]
    assert titres(contenus[0]) == ["Objet 1", "Objet 2"]


def test_ac_01_15_un_objet_indisponible_est_signale(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [annonce(disponible=False)])

    page = visiteur.get("/items", params={"q": "objet"})

    assert titres(page.text) == ["Objet 1"]
    assert "Indisponible" in texte(page.text)


def test_la_saisie_reaffichee_est_echappee(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items", params={"q": '"><script>alert(1)</script>'})

    assert "<script" not in page.text
    assert page.text.count("&lt;script&gt;") == 2  # dans le champ et dans le message


def test_le_catalogue_vide_garde_son_message(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items")

    assert CATALOGUE_VIDE in page.text
    assert AUCUN_RESULTAT not in page.text


def test_un_backend_indisponible_reste_une_page_d_erreur(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", {"detail": "panne"}, 503)

    page = visiteur.get("/items", params={"q": "vélo"})

    assert page.status_code == 503
    assert "trop longue" not in page.text
