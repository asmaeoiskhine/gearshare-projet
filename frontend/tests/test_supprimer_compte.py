"""Feature « Supprimer mon compte » : ce que les pages affichent, avec un faux backend."""
import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api_client import ApiError, api_client
from app.auth import COOKIE_JETON
from tests.conftest import JETON, FauxBackend, texte
from tests.test_mes_reservations import EMPRUNTS, HISTORIQUE, PRETS, VELO, emprunt, pret
from tests.test_page_objet import FORMULAIRE_AVIS, FORMULAIRE_RESERVATION, creneau
from tests.test_page_objet import VELO as OBJET
from tests.test_profil import COMPTE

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


# --- le formulaire dans « Mon compte » --------------------------------------------------------

SECRET = "mon-mot-de-passe"
SAISIE = {"current_password": SECRET, "confirmation": "true"}
MDP_ERRONE = "Le mot de passe actuel est incorrect"
BLOQUE = "Des réservations empêchent la suppression de votre compte."


def bloquante(
    statut: str, role: str = "preteur", numero: int = 1, titre: str = "Vélo de ville"
) -> dict[str, Any]:
    return {
        "id": numero, "item": {"id": 6 + numero, "titre": titre}, "statut": statut, "role": role,
        "date_debut": "2026-09-01", "date_fin": "2026-09-05",
    }


def refuser(faux_backend: FauxBackend, status: int, detail: Any, **corps: Any) -> None:
    faux_backend.repond("GET", "/auth/me", COMPTE)
    faux_backend.repond("DELETE", "/auth/me", {"detail": detail, **corps}, status=status)


def ce_qui_bloque(client: TestClient, faux_backend: FauxBackend, *reservations: Any) -> list[str]:
    """Le texte de chaque réservation affichée après un refus."""
    refuser(faux_backend, 409, BLOQUE, reservations=list(reservations))
    response = client.post("/compte/suppression", data=SAISIE)
    assert response.status_code == 409
    section = response.text.split("<h2>Supprimer mon compte</h2>")[1]
    assert BLOQUE in texte(section)
    elements = [e for e in re.findall(r"<li>(.*?)</li>", section, re.S) if "<a href" in e]
    return [texte(e) for e in elements]


def test_ac_01_1_retour_a_la_connexion_avec_un_message(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    faux_backend.repond("GET", "/auth/me", COMPTE)
    faux_backend.repond("DELETE", "/auth/me", None, status=204)
    assert 'action="/compte/suppression"' in connecte.get("/compte").text

    response = connecte.post("/compte/suppression", data=SAISIE)

    assert response.status_code == 303
    assert response.headers["location"] == "/connexion?compte=supprime"
    assert f'{COOKIE_JETON}=""' in response.headers["set-cookie"]  # cookie effacé
    appel = faux_backend.appels[-1]
    assert json.loads(appel.content) == {"current_password": SECRET, "confirmation": True}
    assert appel.headers["Authorization"] == f"Bearer {JETON}"
    assert "Votre compte est supprimé." in texte(connecte.get(response.headers["location"]).text)


@pytest.mark.parametrize("qui", ["visiteur", "connecte"])
def test_ac_01_7_et_01_11_sans_session_valable_retour_a_la_connexion(
    request: pytest.FixtureRequest, faux_backend: FauxBackend, qui: str
) -> None:
    """Visiteur (AC-01.7), ou compte déjà supprimé depuis un autre appareil (AC-01.11)."""
    refuser(faux_backend, 401, "Identifiants invalides")

    response = request.getfixturevalue(qui).post("/compte/suppression", data=SAISIE)

    assert response.status_code == 303
    assert response.headers["location"] == "/connexion"


@pytest.mark.parametrize(
    ("status", "detail", "affiche"),
    [
        (403, MDP_ERRONE, MDP_ERRONE),
        (409, BLOQUE, BLOQUE),
        (
            422,
            [{"loc": ["body", "confirmation"], "msg": "Value error, Cochez la case"}],
            "Cochez la case",
        ),
    ],
)
def test_ac_01_12_la_page_affiche_la_raison_sans_le_mot_de_passe(
    connecte: TestClient, faux_backend: FauxBackend, status: int, detail: Any, affiche: str
) -> None:
    refuser(faux_backend, status, detail)

    response = connecte.post("/compte/suppression", data=SAISIE)

    assert response.status_code == status
    assert affiche in texte(response.text.split("<h2>Supprimer mon compte</h2>")[1])
    assert SECRET not in response.text


def test_une_case_non_cochee_est_transmise_au_backend(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    refuser(faux_backend, 422, [{"loc": ["body", "confirmation"], "msg": "Cochez la case"}])

    connecte.post("/compte/suppression", data={"current_password": SECRET})

    appel = next(a for a in faux_backend.appels if a.method == "DELETE")
    assert json.loads(appel.content)["confirmation"] is False


def test_ac_01_13_la_page_n_affiche_que_l_erreur_de_mot_de_passe(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    refuser(faux_backend, 403, MDP_ERRONE)

    html = connecte.post("/compte/suppression", data=SAISIE).text

    assert MDP_ERRONE in texte(html)
    assert BLOQUE not in texte(html)
    assert 'href="/items/' not in html


def test_ac_02_3_consigne_de_cloture_pour_le_preteur(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    (ligne,) = ce_qui_bloque(connecte, faux_backend, bloquante("a_cloturer"))
    assert "Clôturez d'abord ce prêt." in ligne


def test_ac_02_4_consigne_le_preteur_doit_cloturer(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    (ligne,) = ce_qui_bloque(connecte, faux_backend, bloquante("a_cloturer", "emprunteur"))
    assert "Le prêteur doit d'abord clôturer ce prêt." in ligne


@pytest.mark.parametrize("role", ["preteur", "emprunteur"])
def test_ac_02_5_consigne_d_annulation_sans_remboursement(
    connecte: TestClient, faux_backend: FauxBackend, role: str
) -> None:
    (ligne,) = ce_qui_bloque(connecte, faux_backend, bloquante("a_venir", role))
    assert "Annulez d'abord cette réservation. L'annulation ne rembourse pas." in ligne


@pytest.mark.parametrize(
    ("role", "consigne"),
    [("preteur", "L'emprunteur doit d'abord payer."), ("emprunteur", "Vous devez d'abord payer.")],
)
def test_ac_02_6_paiement_requis_apparait_dans_la_liste(
    connecte: TestClient, faux_backend: FauxBackend, role: str, consigne: str
) -> None:
    (ligne,) = ce_qui_bloque(connecte, faux_backend, bloquante("a_payer", role))
    assert "Paiement requis" in ligne
    assert consigne in ligne


def test_ac_02_7_objet_dates_et_etat_de_chacune(
    connecte: TestClient, faux_backend: FauxBackend
) -> None:
    lignes = ce_qui_bloque(
        connecte, faux_backend,
        bloquante("en_cours"), bloquante("en_cours", "emprunteur", numero=2, titre="Tente"),
    )

    assert lignes == [
        "Vélo de ville , du 2026-09-01 au 2026-09-05 : En cours "
        "Clôturez ce prêt quand l'objet est revenu.",
        "Tente , du 2026-09-01 au 2026-09-05 : En cours "
        "Rendez l'objet ; le prêteur devra ensuite clôturer ce prêt.",
    ]


@pytest.mark.parametrize(
    ("status", "detail", "messages"),
    [
        (409, "Ce créneau est déjà réservé", ["Ce créneau est déjà réservé"]),
        (422, [{"loc": ["body", "titre"], "msg": "trop court"}], ["titre : trop court"]),
        (503, "Indisponible", ["Indisponible"]),
    ],
)
def test_une_erreur_sans_reservations_garde_ses_messages(
    faux_backend: FauxBackend, status: int, detail: Any, messages: list[str]
) -> None:
    refuser(faux_backend, status, detail)

    with pytest.raises(ApiError) as erreur:
        api_client.delete_account(JETON, SECRET, True)

    assert erreur.value.messages() == messages
    assert erreur.value.reservations == []
