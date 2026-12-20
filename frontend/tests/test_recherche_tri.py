"""Feature « Rechercher et trier les annonces » : docs/features/recherche-tri/."""
import re
from html import unescape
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
    assert 'id="q"' in champ_recherche(page.text)
    assert '<label for="q">Rechercher un objet</label>' in page.text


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


def test_une_recherche_demesuree_affiche_le_meme_message(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    # Chaque espace passe de « + » à « %20 » : httpx refuse l'adresse, trop longue pour lui, avant
    # même d'appeler le backend.
    page = visiteur.get("/items?q=" + "a+" * 20_000)

    assert faux_backend.appels == []
    assert page.status_code == 422
    assert "trop longue : 120 caractères au maximum" in texte(page.text)
    assert "a a a" in champ_recherche(page.text)
    assert titres(page.text) == []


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
    faux_backend.repond("GET", "/items", [annonce(1), annonce(2, disponible=False)])

    page = visiteur.get("/items", params={"q": "objet"})

    badges = re.findall(r'<span class="badge[^"]*">(.*?)</span>', page.text, re.S)
    assert titres(page.text) == ["Objet 1", "Objet 2"]
    assert [texte(badge) for badge in badges] == ["Disponible", "Indisponible"]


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


# --- US-02 — Trier les annonces ----------------------------------------------------------------


def tri_selectionne(html: str) -> list[str]:
    return re.findall(r'<option value="([^"]*)" selected>', html)


@pytest.mark.parametrize(
    ("tri", "libelle"),
    [
        ("prix_croissant", "Prix croissant"),
        ("prix_decroissant", "Prix décroissant"),
        ("meilleure_note", "Meilleure note"),
    ],
)
def test_chaque_tri_est_propose_et_transmis(
    visiteur: TestClient, faux_backend: FauxBackend, tri: str, libelle: str
) -> None:
    faux_backend.repond("GET", "/items", [annonce()])

    page = visiteur.get("/items", params={"tri": tri})

    assert parametres(faux_backend)["tri"] == tri
    assert f'<option value="{tri}" selected>{libelle}</option>' in page.text
    assert tri_selectionne(page.text) == [tri]


def test_ac_02_11_trier_sans_recherche(visiteur: TestClient, faux_backend: FauxBackend) -> None:
    # L'ordre du backend est affiché tel quel.
    faux_backend.repond("GET", "/items", [annonce(2), annonce(3), annonce(1)])

    # Le formulaire envoie aussi le champ de recherche, vide.
    page = visiteur.get("/items", params={"q": "", "tri": "prix_croissant"})

    assert parametres(faux_backend)["tri"] == "prix_croissant"
    assert "q" not in parametres(faux_backend)
    assert titres(page.text) == ["Objet 2", "Objet 3", "Objet 1"]


def test_ac_02_12_le_formulaire_garde_la_recherche_et_le_tri(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [annonce()])

    page = visiteur.get("/items", params={"q": "vélo", "tri": "meilleure_note"})

    envoyes = parametres(faux_backend)
    assert (envoyes["q"], envoyes["tri"]) == ("vélo", "meilleure_note")
    # Le champ et la liste sont dans le même formulaire : ils partent ensemble.
    [formulaire] = re.findall(r'<form method="get" action="/items".*?</form>', page.text, re.S)
    assert 'value="vélo"' in champ_recherche(formulaire)
    assert tri_selectionne(formulaire) == ["meilleure_note"]


def test_une_recherche_trop_longue_garde_le_tri(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", {"detail": []}, 422)

    page = visiteur.get("/items", params={"q": "a" * 121, "tri": "prix_croissant"})

    assert tri_selectionne(page.text) == ["prix_croissant"]


@pytest.mark.parametrize("tri", ["xyz", "", '"><script>'])
def test_ac_02_13_un_tri_inconnu_affiche_l_ordre_par_defaut(
    visiteur: TestClient, faux_backend: FauxBackend, tri: str
) -> None:
    faux_backend.repond("GET", "/items", [annonce(1), annonce(2)])

    page = visiteur.get("/items", params={"tri": tri})

    assert page.status_code == 200
    assert "tri" not in parametres(faux_backend)
    assert titres(page.text) == ["Objet 1", "Objet 2"]
    # Rien n'est sélectionné : le navigateur montre la première option, l'ordre par défaut.
    assert tri_selectionne(page.text) == []
    options = re.findall(r"<option [^>]*>.*?</option>", page.text)
    assert options[0] == '<option value="">Les plus récentes</option>'
    assert 'role="alert"' not in page.text


# --- US-03 — Parcourir toutes les annonces -----------------------------------------------------

PAGE_INEXISTANTE = "Cette page n’existe pas."


def lien(html: str, libelle: str) -> str | None:
    """L'adresse du lien qui porte ce texte, ou None s'il n'y en a pas."""
    for adresse, contenu in re.findall(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>', html, re.S):
        if libelle in texte(contenu):
            return unescape(adresse)
    return None


def annonces(nombre: int) -> list[dict[str, Any]]:
    return [annonce(i) for i in range(1, nombre + 1)]


def test_ac_03_1_vingt_annonces_et_un_lien_suivant(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", annonces(21))

    page = visiteur.get("/items")

    # La 21e annonce demandée n'est pas affichée : elle prouve qu'il y a une suite.
    assert parametres(faux_backend) == {"skip": "0", "limit": "21"}
    assert titres(page.text) == [f"Objet {i}" for i in range(1, 21)]
    assert lien(page.text, "Suivant") == "/items?page=2"
    assert lien(page.text, "Précédent") is None


def test_ac_03_2_la_deuxieme_page_a_seulement_un_lien_precedent(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [annonce(21)])

    page = visiteur.get("/items", params={"page": "2"})

    assert parametres(faux_backend) == {"skip": "20", "limit": "21"}
    assert titres(page.text) == ["Objet 21"]
    assert lien(page.text, "Précédent") == "/items"
    assert lien(page.text, "Suivant") is None


@pytest.mark.parametrize("nombre", [1, 20])
def test_ac_03_3_aucun_lien_jusqu_a_vingt_annonces(
    visiteur: TestClient, faux_backend: FauxBackend, nombre: int
) -> None:
    faux_backend.repond("GET", "/items", annonces(nombre))

    page = visiteur.get("/items")

    assert len(titres(page.text)) == nombre
    assert "Pages de résultats" not in page.text


def test_ac_03_4_suivant_puis_precedent_gardent_la_recherche_et_le_tri(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", annonces(21))
    choix = {"q": "vélo & co", "tri": "prix_croissant"}

    page = visiteur.get("/items", params=choix)
    for libelle, skip in [("Suivant", "20"), ("Suivant", "40"), ("Précédent", "20"), ("Précédent", "0")]:
        adresse = lien(page.text, libelle)
        assert adresse is not None
        page = visiteur.get(adresse)

        assert parametres(faux_backend) == {**choix, "skip": skip, "limit": "21"}
        assert 'value="vélo &amp; co"' in champ_recherche(page.text)
        assert tri_selectionne(page.text) == ["prix_croissant"]


@pytest.mark.parametrize("numero", ["0", "000", "-1", "abc", "1.5", "", "²", "٣"])
def test_ac_03_6_un_numero_invalide_affiche_la_premiere_page(
    visiteur: TestClient, faux_backend: FauxBackend, numero: str
) -> None:
    faux_backend.repond("GET", "/items", annonces(21))

    page = visiteur.get("/items", params={"q": "objet", "tri": "meilleure_note", "page": numero})

    assert page.status_code == 200
    assert parametres(faux_backend) == {
        "q": "objet", "tri": "meilleure_note", "skip": "0", "limit": "21",
    }
    assert lien(page.text, "Précédent") is None
    assert 'role="alert"' not in page.text


def test_ac_03_7_une_page_au_dela_de_la_derniere(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items", params={"tri": "prix_croissant", "page": "3"})

    assert page.status_code == 200
    assert PAGE_INEXISTANTE in page.text
    assert lien(page.text, "première page") == "/items?tri=prix_croissant"
    assert titres(page.text) == []
    assert CATALOGUE_VIDE not in page.text


def test_page_2_d_une_recherche_sans_resultat(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items", params={"q": "vélo & co", "page": "2"})

    assert PAGE_INEXISTANTE in page.text
    assert AUCUN_RESULTAT not in page.text
    assert lien(page.text, "première page") == "/items?q=v%C3%A9lo+%26+co"


@pytest.mark.parametrize("numero", ["999999999999", "9" * 5000])
def test_un_numero_de_page_enorme_affiche_page_inexistante(
    visiteur: TestClient, faux_backend: FauxBackend, numero: str
) -> None:
    faux_backend.repond("GET", "/items", [])

    page = visiteur.get("/items", params={"page": numero})

    assert page.status_code == 200
    assert PAGE_INEXISTANTE in page.text
    assert parametres(faux_backend)["skip"] == "19999980"  # borné à la page 1 000 000


def test_ac_03_8_le_formulaire_ramene_a_la_premiere_page(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", annonces(21))

    page = visiteur.get("/items", params={"q": "objet", "page": "3"})

    # Le formulaire n'envoie que la recherche et le tri, jamais le numéro de page.
    [formulaire] = re.findall(r'<form method="get" action="/items".*?</form>', page.text, re.S)
    assert re.findall(r'name="([^"]*)"', formulaire) == ["q", "tri"]
