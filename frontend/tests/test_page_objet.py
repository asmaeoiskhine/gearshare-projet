"""Page d'un objet : ce qu'elle affiche, avec un faux backend (voir conftest.py)."""
import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import JETON, FauxBackend, texte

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
    accepter: bool = False, refuser: bool = False, payer: bool = False,
    annuler: bool = False, cloturer: bool = False, avis: bool = False, **champs: Any,
) -> dict[str, Any]:
    return {
        "id": numero, "date_debut": "2026-09-01", "date_fin": "2026-09-05", "statut": statut,
        "peut_accepter": accepter, "peut_refuser": refuser, "peut_payer": payer,
        "peut_annuler": annuler, "peut_cloturer": cloturer, "peut_laisser_avis": avis, **champs,
    }


def page_avec(client: TestClient, faux_backend: FauxBackend, *creneaux: dict[str, Any]) -> str:
    faux_backend.repond("GET", "/items/7/creneaux", list(creneaux))
    response = client.get("/items/7")
    assert response.status_code == 200
    return response.text


def cartes(html: str) -> list[str]:
    """Le texte de chaque créneau affiché."""
    return [
        texte(carte)
        for carte in re.findall(r'<article class="reservation-card">(.*?)</article>', html, re.S)
    ]


FORMULAIRE_AVIS = 'action="/reservations/1/avis"'
FORMULAIRE_RESERVATION = 'action="/items/7/reservations"'
PANNEAU_RESERVATION = "Demander cet objet"


def formulaires_statut(html: str) -> list[tuple[str, str, str, str]]:
    """(bouton, adresse, statut envoyé, objet) de chaque formulaire qui change un statut.

    Le libellé seul ne prouve rien : « Annuler » pourrait envoyer « terminee »."""
    resultat = []
    for adresse, contenu in re.findall(
        r'<form method="post" action="(/reservations/\d+)">(.*?)</form>', html, re.S
    ):
        champs = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', contenu))
        bouton = texte(re.search(r"<button.*?</button>", contenu, re.S).group())
        resultat.append((bouton, adresse, champs["statut"], champs["item_id"]))
    return resultat


@pytest.fixture(autouse=True)
def velo(faux_backend: FauxBackend) -> None:
    faux_backend.repond("GET", "/items/7", VELO)
    faux_backend.repond("GET", "/items/7/avis", [])
    faux_backend.repond("GET", "/items/7/actions", {"peut_reserver": True})


def test_ac_04_8_un_visiteur_voit_l_objet_sans_creneau(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    response = visiteur.get("/items/7")

    assert response.status_code == 200
    assert "Vélo de ville" in texte(response.text)
    assert cartes(response.text) == []
    # Le frontend ne demande même pas les créneaux.
    assert not [c for c in faux_backend.chemins() if "reservations" in c or "creneaux" in c]


# --- US-04 — Les créneaux, sans l'emprunteur ----------------------------------------------------


def test_ac_04_6_la_page_n_affiche_pas_l_emprunteur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    # Le backend n'envoie pas ce nom. Même s'il le faisait par erreur, la page ne le montre pas.
    html = page_avec(connecte, faux_backend, creneau(emprunteur="Bob", borrower_id=424242))

    assert cartes(html) == ["Du 2026-09-01 au 2026-09-05 En cours"]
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

    assert cartes(html) == [f"Du debut-{i} au fin-{i} Terminée" for i in range(105, 0, -1)]


# --- US-05 — Seulement les actions permises -----------------------------------------------------


def test_ac_05_1_les_deux_boutons(connecte: TestClient, faux_backend: FauxBackend) -> None:
    # Deux créneaux : chaque bouton doit viser le sien.
    html = page_avec(
        connecte, faux_backend,
        creneau(12, annuler=True, cloturer=True), creneau(34, annuler=True, cloturer=True),
    )

    assert formulaires_statut(html) == [
        ("Annuler", "/reservations/12", "annulee", "7"),
        ("Clôturer le prêt", "/reservations/12", "terminee", "7"),
        ("Annuler", "/reservations/34", "annulee", "7"),
        ("Clôturer le prêt", "/reservations/34", "terminee", "7"),
    ]


def test_ac_05_2_annuler_sans_cloturer(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau(12, annuler=True))

    assert formulaires_statut(html) == [("Annuler", "/reservations/12", "annulee", "7")]


def test_ac_05_3_aucun_bouton_pour_un_tiers(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau())

    assert formulaires_statut(html) == []


@pytest.mark.parametrize("statut", ["terminee", "annulee"])
def test_ac_05_4_aucun_bouton_terminee_ou_annulee(
    connecte: TestClient, faux_backend: FauxBackend, statut: str
) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut=statut))

    assert formulaires_statut(html) == []


def test_ac_05_5_formulaire_et_phrase(connecte: TestClient, faux_backend: FauxBackend) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut="terminee", avis=True))

    assert FORMULAIRE_AVIS in html
    assert "Votre avis sera public, sans votre nom" in texte(html)


def test_ac_05_6_pas_de_formulaire_pour_les_autres(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, creneau(statut="terminee"))

    assert FORMULAIRE_AVIS not in html
    assert "Envoyer mon avis" not in html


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


def test_ac_05_10_formulaire_de_reservation_si_permis(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend)

    assert FORMULAIRE_RESERVATION in html
    assert PANNEAU_RESERVATION in html
    appel = next(a for a in faux_backend.appels if a.url.path == "/items/7/actions")
    assert appel.headers["Authorization"] == f"Bearer {JETON}"


def test_ac_05_10_pas_de_formulaire_de_reservation_si_non_permis(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/actions", {"peut_reserver": False})

    html = page_avec(connecte, faux_backend)

    assert FORMULAIRE_RESERVATION not in html
    assert PANNEAU_RESERVATION not in html


def test_ac_05_11_objet_indisponible_sans_formulaire(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7", {**VELO, "disponible": False})
    faux_backend.repond("GET", "/items/7/actions", {"peut_reserver": False})

    html = page_avec(connecte, faux_backend)

    assert "Cet objet n’est pas disponible pour le moment." in texte(html)
    assert PANNEAU_RESERVATION not in html
    assert FORMULAIRE_RESERVATION not in html


def test_le_refus_reste_affiche_sans_le_formulaire(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    # L'objet est devenu indisponible pendant que l'utilisateur choisissait ses dates.
    refus = "Ce matériel n'est pas disponible"
    faux_backend.repond("GET", "/items/7/creneaux", [])
    faux_backend.repond("GET", "/items/7/actions", {"peut_reserver": False})
    faux_backend.repond("POST", "/reservations", {"detail": refus}, status=409)

    response = connecte.post(
        "/items/7/reservations", data={"date_debut": "2026-10-01", "date_fin": "2026-10-03"}
    )

    assert response.status_code == 409
    # Dans le panneau de réservation : le message ne peut pas être pris pour un refus d'avis.
    panneau = response.text.split('<aside class="booking-panel">')[1]
    assert PANNEAU_RESERVATION in panneau
    assert refus in texte(panneau)
    assert FORMULAIRE_RESERVATION not in response.text


@pytest.mark.parametrize(
    ("disponible", "message"),
    [(True, "Connectez-vous pour demander"), (False, "Cet objet n’est pas disponible")],
)
def test_un_visiteur_est_invite_a_se_connecter(
    visiteur: TestClient, faux_backend: FauxBackend, disponible: bool, message: str
) -> None:
    faux_backend.repond("GET", "/items/7", {**VELO, "disponible": disponible})

    html = visiteur.get("/items/7").text

    assert message in texte(html)
    assert FORMULAIRE_RESERVATION not in html
    # Le backend ne répond sur les actions qu'à un utilisateur connecté.
    assert "/items/7/actions" not in faux_backend.chemins()


def test_les_huit_libelles_de_statut(connecte: TestClient, faux_backend: FauxBackend) -> None:
    codes = [
        "en_attente", "a_payer", "a_venir", "en_cours", "a_cloturer", "refusee", "annulee", "terminee",
    ]
    html = page_avec(connecte, faux_backend, *[creneau(i, code) for i, code in enumerate(codes)])

    badges = re.findall(r'<span class="badge badge-(\w+)">(.*?)</span>', html)
    assert badges == list(zip(codes, [
        "En attente", "Paiement requis", "À venir", "En cours", "À clôturer",
        "Refusée", "Annulée", "Terminée",
    ]))


# --- Demandes et paiement (integration.md) ------------------------------------------------------


def test_le_proprietaire_peut_accepter_ou_refuser(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, creneau(12, "en_attente", accepter=True, refuser=True))

    assert formulaires_statut(html) == [
        ("Accepter", "/reservations/12", "active", "7"),
        ("Refuser", "/reservations/12", "refusee", "7"),
    ]


def test_l_emprunteur_peut_retirer_sa_demande(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    html = page_avec(connecte, faux_backend, creneau(12, "en_attente", annuler=True))

    assert formulaires_statut(html) == [("Retirer la demande", "/reservations/12", "annulee", "7")]


@pytest.mark.parametrize("payer", [True, False])
def test_le_bouton_payer_suit_le_backend(
    connecte: TestClient, faux_backend: FauxBackend, payer: bool
) -> None:
    html = page_avec(connecte, faux_backend, creneau(12, "a_payer", payer=payer))

    assert ('action="/items/7/reservations/12/payer"' in html) is payer
    assert ("Payer par carte avec Stripe" in html) is payer
    assert formulaires_statut(html) == []


@pytest.mark.parametrize("statut", ["en_attente", "a_payer"])
def test_un_tiers_voit_la_demande_sans_bouton(
    connecte: TestClient, faux_backend: FauxBackend, statut: str
) -> None:
    html = page_avec(connecte, faux_backend, creneau(12, statut))

    assert len(cartes(html)) == 1
    assert "<button" not in html.split('<article class="reservation-card">')[1].split("</article>")[0]


def test_payer_redirige_vers_stripe(connecte: TestClient, faux_backend: FauxBackend) -> None:
    adresse = "https://checkout.stripe.test/session"
    faux_backend.repond("POST", "/reservations/12/paiement", {"checkout_url": adresse})

    response = connecte.post("/items/7/reservations/12/payer")

    assert (response.status_code, response.headers["location"]) == (303, adresse)


@pytest.mark.parametrize(
    ("statut", "message"),
    [("annulee", "La demande ou réservation est annulée."), ("terminee", "Le prêt est clôturé."),
     ("active", "La demande est acceptée."), ("refusee", "La demande est refusée")],
)
def test_le_statut_choisi_est_transmis_au_backend(
    connecte: TestClient, faux_backend: FauxBackend, statut: str, message: str
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [])
    faux_backend.repond("PATCH", "/reservations/12", {})

    redirection = connecte.post("/reservations/12", data={"item_id": 7, "statut": statut})

    (appel,) = faux_backend.appels
    assert (appel.method, appel.url.path) == ("PATCH", "/reservations/12")
    assert json.loads(appel.content) == {"statut": statut}
    assert message in texte(connecte.get(redirection.headers["location"]).text)


@pytest.mark.parametrize(
    ("statut", "message"),
    [
        ("annulee", "Cette demande ou réservation ne peut plus être annulée."),
        ("terminee", "Ce prêt ne peut pas être clôturé."),
        ("active", "Cette demande ne peut plus être traitée."),
        ("refusee", "Cette demande ne peut plus être traitée."),
    ],
)
def test_message_quand_l_action_arrive_trop_tard(
    connecte: TestClient, faux_backend: FauxBackend, statut: str, message: str
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [creneau(statut="terminee")])
    faux_backend.repond("PATCH", "/reservations/1", {"detail": "refus"}, status=409)

    redirection = connecte.post("/reservations/1", data={"item_id": 7, "statut": statut})
    page = connecte.get(redirection.headers["location"])

    assert message in texte(page.text)


# --- US-06 — Les avis ---------------------------------------------------------------------------


def test_ac_06_6_les_creneaux_n_affichent_pas_l_avis(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    # Même si le backend joignait l'avis par erreur, la carte ne le montre pas.
    html = page_avec(
        connecte, faux_backend, creneau(statut="terminee", avis_laisse={"note": 5}, note=5)
    )

    assert cartes(html) == ["Du 2026-09-01 au 2026-09-05 Terminée"]


def un_avis(note: int = 5, commentaire: str | None = "Parfait", jour: str = "2026-09-10", **champs: Any) -> dict[str, Any]:
    return {"note": note, "commentaire": commentaire, "date_avis": jour, **champs}


def section_avis(html: str) -> str:
    """Le HTML de la section « Avis », sans son titre."""
    return html.split("<h2>Avis</h2>")[1].split("</section>")[0]


def test_ac_06_1_section_avis_pour_un_visiteur(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/avis", [un_avis()])

    response = visiteur.get("/items/7")

    assert texte(section_avis(response.text)) == "5 / 5 — le 2026-09-10 Parfait"


@pytest.mark.parametrize("qui", ["visiteur", "connecte"])
def test_ac_06_2_ni_auteur_ni_dates_du_pret(
    request: pytest.FixtureRequest, faux_backend: FauxBackend, qui: str
) -> None:
    faux_backend.repond("GET", "/items/7/creneaux", [])
    # Même si le backend envoyait ces champs par erreur, la page ne les montre pas.
    faux_backend.repond("GET", "/items/7/avis", [
        un_avis(auteur="Bob", date_debut="2026-09-01", date_fin="2026-09-05")
    ])

    html = request.getfixturevalue(qui).get("/items/7").text

    assert "Parfait" in html
    for interdit in ["Bob", "2026-09-01", "2026-09-05"]:
        assert interdit not in html


def test_ac_06_3_la_page_garde_l_ordre(visiteur: TestClient, faux_backend: FauxBackend) -> None:
    faux_backend.repond("GET", "/items/7/avis", [
        un_avis(commentaire=f"avis-{i}-") for i in range(105, 0, -1)
    ])

    html = section_avis(visiteur.get("/items/7").text)

    positions = [html.index(f"avis-{i}-") for i in range(105, 0, -1)]
    assert positions == sorted(positions)


def test_ac_06_4_note_et_date_seules(visiteur: TestClient, faux_backend: FauxBackend) -> None:
    faux_backend.repond("GET", "/items/7/avis", [un_avis(3, None)])

    assert texte(section_avis(visiteur.get("/items/7").text)) == "3 / 5 — le 2026-09-10"


def test_ac_06_5_message_sans_avis(visiteur: TestClient) -> None:
    html = visiteur.get("/items/7").text

    assert texte(section_avis(html)) == "Cet objet n'a pas encore d'avis."


def test_ac_06_7_la_page_demande_les_avis_de_cet_objet(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    visiteur.get("/items/7")

    assert [c for c in faux_backend.chemins() if c.endswith("/avis")] == ["/items/7/avis"]


def test_ac_06_8_le_html_d_un_commentaire_est_affiche_comme_du_texte(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/7/avis", [un_avis(commentaire="<script>alert(1)</script>")])

    html = visiteur.get("/items/7").text

    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_ac_06_9_un_objet_inconnu_affiche_une_page_introuvable(
    visiteur: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/items/8", {"detail": "Item 8 introuvable"}, status=404)

    response = visiteur.get("/items/8")

    assert response.status_code == 404
    assert "Cette page n'existe pas ou plus." in texte(response.text)
