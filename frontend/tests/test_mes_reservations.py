"""Pages « Mes réservations » : ce qu'elles affichent, avec un faux backend (voir conftest.py)."""
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import JETON, FauxBackend, lignes, texte

ACCUEIL = "/mes-reservations"
PRETS = "/mes-reservations/prets"
EMPRUNTS = "/mes-reservations/emprunts"
HISTORIQUE = "/mes-reservations/historique"
VELO = {"id": 7, "titre": "Vélo de ville"}
TENTE = {"id": 8, "titre": "Tente"}
CODES = [
    "en_attente", "a_payer", "a_venir", "en_cours", "a_cloturer", "refusee", "annulee", "terminee",
]
LIBELLES = [
    "En attente", "Paiement requis", "À venir", "En cours", "À clôturer", "Refusée", "Annulée", "Terminée",
]


def pret(numero: int = 1, statut: str = "terminee", **champs: Any) -> dict[str, Any]:
    return {
        "id": numero, "date_debut": "2026-09-01", "date_fin": "2026-09-05", "statut": statut,
        "emprunteur": "Bob", "avis": None, **champs,
    }


def emprunt(numero: int = 1, statut: str = "terminee", **champs: Any) -> dict[str, Any]:
    return {
        "id": numero, "item": VELO, "proprietaire": "Alice", "date_debut": "2026-09-01",
        "date_fin": "2026-09-05", "statut": statut, "avis": None, **champs,
    }


def page_prets(client: TestClient, faux_backend: FauxBackend, *groupes: tuple[dict, list[dict]]) -> str:
    faux_backend.repond(
        "GET", "/reservations/prets", [{"item": item, "prets": prets} for item, prets in groupes]
    )
    response = client.get(PRETS)
    assert response.status_code == 200
    return response.text


def page_emprunts(client: TestClient, faux_backend: FauxBackend, *emprunts: dict[str, Any]) -> str:
    faux_backend.repond("GET", "/reservations/emprunts", list(emprunts))
    response = client.get(EMPRUNTS)
    assert response.status_code == 200
    return response.text


def titres(html: str) -> list[str]:
    return [texte(t) for t in re.findall(r"<h2>(.*?)</h2>", html, re.S)]


def verifier_lecture_seule(html: str) -> None:
    """Le seul formulaire de la page est celui de déconnexion, dans le menu."""
    assert re.findall(r'<form[^>]*action="([^"]*)"', html) == ["/deconnexion"]


# --- US-01 — Accéder à mes réservations -----------------------------------------------------------


def test_ac_01_1_le_menu_mene_aux_deux_pages(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])
    menu = connecte.get("/items").text.split("<nav ")[1].split("</nav>")[0]
    assert f'<a href="{ACCUEIL}">Mes réservations</a>' in menu
    assert '<a href="/compte">Mon compte</a>' in menu

    accueil = connecte.get(ACCUEIL)

    assert accueil.status_code == 200
    contenu = accueil.text.split("<main ")[1]
    assert re.findall(r'<a href="([^"]*)">([^<]*)</a>', contenu) == [
        (PRETS, "Mes prêts"), (EMPRUNTS, "Mes emprunts"), (HISTORIQUE, "Historique"),
    ]
    assert "<h1>Mes prêts</h1>" in page_prets(connecte, faux_backend)
    assert "<h1>Mes emprunts</h1>" in page_emprunts(connecte, faux_backend)
    historique = connecte.get(HISTORIQUE)
    assert historique.status_code == 200
    assert "<h1>Historique des réservations</h1>" in historique.text


def test_ac_01_2_le_lien_est_absent_pour_un_visiteur(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items", [])

    assert "Mes réservations" not in visiteur.get("/items").text


@pytest.mark.parametrize("adresse", [ACCUEIL, PRETS, EMPRUNTS, HISTORIQUE])
def test_ac_01_3_la_connexion_ramene_a_la_page_demandee(
    visiteur: TestClient, faux_backend: FauxBackend, adresse: str
) -> None:
    for chemin in ["/reservations/prets", "/reservations/emprunts"]:
        faux_backend.repond("GET", chemin, {"detail": "Identifiants invalides"}, status=401)
    faux_backend.repond("POST", "/auth/login", {"access_token": JETON, "expires_in": 900})

    refus = visiteur.get(adresse)
    assert refus.status_code == 303
    assert refus.headers["location"].startswith("/connexion?")

    page = visiteur.get(refus.headers["location"]).text
    suivant = re.search(r'name="suivant" value="([^"]*)"', page).group(1)
    connexion = visiteur.post(
        "/connexion", data={"email": "bob@esiee.fr", "password": "x", "suivant": suivant}
    )

    assert connexion.status_code == 303
    assert connexion.headers["location"] == adresse


def test_ac_01_1_l_historique_reunit_prets_et_emprunts_terminaux(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond(
        "GET",
        "/reservations/prets",
        [{"item": VELO, "prets": [
            pret(1, "terminee", date_debut="2026-08-01"),
            pret(2, "annulee", date_debut="2026-07-01"),
            pret(3, "refusee", date_debut="2026-06-01"),
        ]}],
    )
    faux_backend.repond(
        "GET",
        "/reservations/emprunts",
        [
            emprunt(4, "terminee", item=TENTE, date_debut="2026-09-01"),
            emprunt(5, "annulee", date_debut="2026-05-01"),
        ],
    )

    response = connecte.get(HISTORIQUE)

    assert response.status_code == 200
    assert lignes(response.text) == [
        "Emprunteur Tente Alice 2026-09-01 2026-09-05 Terminée",
        "Prêteur Vélo de ville Bob 2026-08-01 2026-09-05 Terminée",
        "Prêteur Vélo de ville Bob 2026-07-01 2026-09-05 Annulée",
        "Prêteur Vélo de ville Bob 2026-06-01 2026-09-05 Refusée",
        "Emprunteur Vélo de ville Alice 2026-05-01 2026-09-05 Annulée",
    ]
    assert '<a href="/items/8">Tente</a>' in response.text
    assert faux_backend.chemins() == ["/reservations/prets", "/reservations/emprunts"]
    assert [appel.headers["Authorization"] for appel in faux_backend.appels] == [
        f"Bearer {JETON}", f"Bearer {JETON}",
    ]


def test_ac_01_2_aucune_reservation_active_dans_l_historique(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond(
        "GET",
        "/reservations/prets",
        [{"item": VELO, "prets": [pret(i, statut) for i, statut in enumerate(CODES[:5])]}],
    )
    faux_backend.repond(
        "GET",
        "/reservations/emprunts",
        [emprunt(i, statut) for i, statut in enumerate(CODES[:5])],
    )

    response = connecte.get(HISTORIQUE)

    assert response.status_code == 200
    assert "<table" not in response.text
    assert "En attente" not in response.text
    assert "Paiement requis" not in response.text
    assert "À venir" not in response.text
    assert "En cours" not in response.text
    assert "À clôturer" not in response.text


def test_ac_01_3_aucun_historique_affiche_un_message(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/reservations/prets", [])
    faux_backend.repond("GET", "/reservations/emprunts", [])

    response = connecte.get(HISTORIQUE)

    assert response.status_code == 200
    assert "Vous n'avez encore aucune réservation terminée, refusée ou annulée." in texte(
        response.text
    )
    assert "<table" not in response.text


# --- US-02 — Mes prêts ----------------------------------------------------------------------------


def test_ac_02_1_objets_emprunteurs_dates_statuts(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_prets(
        connecte, faux_backend,
        (VELO, [pret(1, "en_cours"), pret(2, emprunteur="Carol", date_debut="2026-08-01", date_fin="2026-08-03")]),
        (TENTE, [pret(3, "annulee")]),
    )

    assert titres(html) == ["Vélo de ville", "Tente"]
    assert lignes(html) == [
        "Bob 2026-09-01 2026-09-05 En cours",
        "Carol 2026-08-01 2026-08-03 Terminée",
        "Bob 2026-09-01 2026-09-05 Annulée",
    ]


def test_ac_02_2_les_huit_libelles(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_prets(connecte, faux_backend, (VELO, [pret(i, c) for i, c in enumerate(CODES)]))

    assert [ligne.removeprefix("Bob 2026-09-01 2026-09-05 ") for ligne in lignes(html)] == LIBELLES


def test_ac_02_3_avis_affiche_ou_absent(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_prets(connecte, faux_backend, (VELO, [
        pret(1, avis={"note": 5, "commentaire": "Parfait"}),
        pret(2, avis={"note": 3, "commentaire": None}),
        pret(3),
    ]))

    assert lignes(html) == [
        "Bob 2026-09-01 2026-09-05 Terminée 5 / 5 Parfait",
        "Bob 2026-09-01 2026-09-05 Terminée 3 / 5",
        "Bob 2026-09-01 2026-09-05 Terminée",
    ]


def test_ac_02_4_seuls_les_objets_recus_sont_affiches(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_prets(connecte, faux_backend, (VELO, [pret()]))

    assert titres(html) == ["Vélo de ville"]
    # La page ne va pas chercher d'autres objets ailleurs.
    assert faux_backend.chemins() == ["/reservations/prets"]


def test_ac_02_5_la_page_garde_l_ordre(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_prets(
        connecte, faux_backend,
        (TENTE, [pret(1, date_debut="2026-09-03"), pret(2, date_debut="2026-06-01")]),
        (VELO, [pret(3, date_debut="2026-08-01"), pret(4, date_debut="2026-07-01")]),
    )

    assert titres(html) == ["Tente", "Vélo de ville"]
    assert [ligne.split()[1] for ligne in lignes(html)] == [
        "2026-09-03", "2026-06-01", "2026-08-01", "2026-07-01",
    ]


def test_ac_02_6_message_aucun_pret(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_prets(connecte, faux_backend)

    assert "Vous n'avez encore aucun prêt." in texte(html)
    assert "<table" not in html


def test_ac_02_7_lien_vers_l_objet_et_aucune_action(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_prets(connecte, faux_backend, (VELO, [pret(i, c) for i, c in enumerate(CODES)]))

    assert '<a href="/items/7">Vélo de ville</a>' in html
    verifier_lecture_seule(html)


def test_ac_02_8_la_page_envoie_le_jeton_de_l_utilisateur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    page_prets(connecte, faux_backend)

    assert [a.headers["Authorization"] for a in faux_backend.appels] == [f"Bearer {JETON}"]


def test_ac_02_9_plus_de_100_lignes(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_prets(connecte, faux_backend, (VELO, [pret(i) for i in range(105)]))

    assert len(lignes(html)) == 105


# --- US-03 — Mes emprunts -------------------------------------------------------------------------


def test_ac_03_1_objet_proprietaire_dates_statut(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_emprunts(
        connecte, faux_backend, emprunt(1, "en_cours"), emprunt(2, item=TENTE, proprietaire="Carol")
    )

    assert lignes(html) == [
        "Vélo de ville Alice 2026-09-01 2026-09-05 En cours",
        "Tente Carol 2026-09-01 2026-09-05 Terminée",
    ]


def test_ac_03_2_les_huit_libelles(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_emprunts(connecte, faux_backend, *[emprunt(i, c) for i, c in enumerate(CODES)])

    debut = "Vélo de ville Alice 2026-09-01 2026-09-05 "
    assert [ligne.removeprefix(debut) for ligne in lignes(html)] == LIBELLES


def test_ac_03_3_libelle_en_cours(connecte: TestClient, faux_backend: FauxBackend) -> None:
    # Les dates sont passées : la page affiche le statut du backend, elle ne le recalcule pas.
    html = page_emprunts(
        connecte, faux_backend, emprunt(1, "en_cours", date_debut="2020-01-01", date_fin="2020-01-02")
    )

    assert lignes(html) == ["Vélo de ville Alice 2020-01-01 2020-01-02 En cours"]


def test_ac_03_4_libelle_a_cloturer(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_emprunts(connecte, faux_backend, emprunt(1, "a_cloturer"))

    assert lignes(html) == ["Vélo de ville Alice 2026-09-01 2026-09-05 À clôturer"]


def test_ac_03_5_avis_affiche_ou_absent(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_emprunts(
        connecte, faux_backend,
        emprunt(1, avis={"note": 5, "commentaire": "Parfait"}),
        emprunt(2, avis={"note": 3, "commentaire": None}),
        emprunt(3),
    )

    assert lignes(html) == [
        "Vélo de ville Alice 2026-09-01 2026-09-05 Terminée 5 / 5 Parfait",
        "Vélo de ville Alice 2026-09-01 2026-09-05 Terminée 3 / 5",
        "Vélo de ville Alice 2026-09-01 2026-09-05 Terminée",
    ]


def test_ac_03_6_la_page_garde_l_ordre(connecte: TestClient, faux_backend: FauxBackend) -> None:
    debuts = ["2026-09-01", "2026-08-01", "2026-07-01"]
    html = page_emprunts(
        connecte, faux_backend,
        *[emprunt(i, date_debut=d, date_fin="2026-12-01") for i, d in enumerate(debuts)],
    )

    assert re.findall(r"<td>(\d{4}-\d\d-\d\d)</td>\s*<td>2026-12-01</td>", html) == debuts


def test_ac_03_7_message_aucun_emprunt(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_emprunts(connecte, faux_backend)

    assert "Vous n'avez encore aucun emprunt." in texte(html)
    assert "<table" not in html


def test_ac_03_8_lien_vers_l_objet_et_aucune_action(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_emprunts(connecte, faux_backend, *[emprunt(i, c) for i, c in enumerate(CODES)])

    assert '<a href="/items/7">Vélo de ville</a>' in html
    verifier_lecture_seule(html)


def test_ac_03_9_la_page_envoie_le_jeton_de_l_utilisateur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    page_emprunts(connecte, faux_backend)

    assert [a.headers["Authorization"] for a in faux_backend.appels] == [f"Bearer {JETON}"]


def test_ac_03_10_plus_de_100_lignes(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_emprunts(connecte, faux_backend, *[emprunt(i) for i in range(105)])

    assert len(lignes(html)) == 105


# --- US-06 — Un commentaire reste du texte --------------------------------------------------------


@pytest.mark.parametrize("page", ["prets", "emprunts"])
def test_ac_06_8_le_html_d_un_commentaire_est_affiche_comme_du_texte(
    connecte: TestClient, faux_backend: FauxBackend, page: str
) -> None:
    avis = {"note": 1, "commentaire": "<script>alert(1)</script>"}
    if page == "prets":
        html = page_prets(connecte, faux_backend, (VELO, [pret(avis=avis)]))
    else:
        html = page_emprunts(connecte, faux_backend, emprunt(avis=avis))

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
