"""Acceptance tests for booking requests and owner decisions."""
from datetime import timedelta

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Reservation
from app.repositories.reservation import ReservationRepository


def _payload(item_id: int, start: str = "2026-11-01", end: str = "2026-11-05") -> dict[str, object]:
    return {"item_id": item_id, "date_debut": start, "date_fin": end}


def test_ac_01_1_creer_une_demande_en_attente(
    client_bob: TestClient, item_velo
) -> None:
    response = client_bob.post("/reservations", json=_payload(item_velo.id))

    assert response.status_code == 201
    assert response.json()["statut"] == "en_attente"


def test_ac_01_2_un_anonyme_ne_peut_pas_demander(
    client: TestClient, item_velo, db: Session
) -> None:
    response = client.post("/reservations", json=_payload(item_velo.id))

    assert response.status_code == 401
    assert db.query(Reservation).count() == 0


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-11-05", "2026-11-01"), ("2026-11-01", "2026-11-01")],
)
def test_ac_01_3_une_periode_invalide_est_refusee(
    client_bob: TestClient, item_velo, db: Session, start: str, end: str
) -> None:
    response = client_bob.post("/reservations", json=_payload(item_velo.id, start, end))

    assert response.status_code == 422
    assert db.query(Reservation).count() == 0


def test_ac_01_4_un_utilisateur_ne_peut_pas_demander_son_propre_item(
    client_alice: TestClient, item_velo, db: Session
) -> None:
    response = client_alice.post("/reservations", json=_payload(item_velo.id))

    assert response.status_code == 409
    assert db.query(Reservation).count() == 0


@pytest.mark.parametrize(
    ("fixture_name", "start", "end"),
    [
        ("reservation_active", "2026-09-03", "2026-09-08"),
        ("reservation_en_attente", "2026-10-03", "2026-10-08"),
    ],
)
def test_ac_01_5_un_chevauchement_actif_ou_en_attente_est_refuse(
    request: pytest.FixtureRequest,
    fixture_name: str,
    start: str,
    end: str,
    client_carol: TestClient,
    item_velo,
) -> None:
    request.getfixturevalue(fixture_name)

    response = client_carol.post("/reservations", json=_payload(item_velo.id, start, end))

    assert response.status_code == 409


def test_ac_01_6_une_collision_de_base_est_traduite_en_409(
    client_carol: TestClient,
    reservation_active: Reservation,
    item_velo,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ReservationRepository, "find_chevauchements", lambda *args: [])

    response = client_carol.post(
        "/reservations", json=_payload(item_velo.id, "2026-09-03", "2026-09-08")
    )

    assert response.status_code == 409
    db.refresh(reservation_active)
    assert reservation_active.statut == "active"


def test_ac_02_1_le_proprietaire_accepte_une_demande_qui_attend_le_paiement(
    client_alice: TestClient, reservation_en_attente: Reservation
) -> None:
    response = client_alice.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "active"}
    )

    assert response.status_code == 200
    assert response.json()["statut"] == "a_payer"


def test_ac_02_2_le_proprietaire_refuse_une_demande_et_libere_le_creneau(
    client_alice: TestClient,
    client_carol: TestClient,
    reservation_en_attente: Reservation,
    item_velo,
) -> None:
    refus = client_alice.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "refusee"}
    )
    nouvelle_demande = client_carol.post(
        "/reservations",
        json=_payload(item_velo.id, "2026-10-01", "2026-10-05"),
    )

    assert refus.status_code == 200
    assert refus.json()["statut"] == "refusee"
    assert nouvelle_demande.status_code == 201


@pytest.mark.parametrize("who", ["client_bob", "client_carol"], ids=["emprunteur", "autre"])
@pytest.mark.parametrize("status", ["active", "refusee"])
def test_ac_02_3_un_non_proprietaire_ne_peut_pas_traiter_la_demande(
    request: pytest.FixtureRequest,
    who: str,
    status: str,
    reservation_en_attente: Reservation,
    db: Session,
) -> None:
    response = request.getfixturevalue(who).patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": status}
    )

    assert response.status_code == 403
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "en_attente"


def test_ac_02_4_traiter_une_demande_inexistante_renvoie_404(
    client_alice: TestClient,
) -> None:
    response = client_alice.patch("/reservations/999999", json={"statut": "active"})

    assert response.status_code == 404


@pytest.mark.parametrize(
    "current_status", ["a_payer", "active", "refusee", "annulee", "terminee"]
)
def test_ac_02_5_seule_une_demande_en_attente_peut_etre_traitee(
    client_alice: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
    current_status: str,
) -> None:
    reservation_en_attente.statut = current_status
    db.flush()

    response = client_alice.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "active"}
    )

    assert response.status_code == 409
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == current_status


def test_ac_02_6_un_anonyme_ne_peut_pas_traiter_une_demande(
    client: TestClient, reservation_en_attente: Reservation, db: Session
) -> None:
    response = client.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "active"}
    )

    assert response.status_code == 401
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "en_attente"


def test_ac_03_1_le_statut_de_la_demande_est_visible(
    client_bob: TestClient, reservation_en_attente: Reservation
) -> None:
    response = client_bob.get("/reservations", params={"item_id": reservation_en_attente.item_id})

    assert response.status_code == 200
    assert response.json()[0]["statut"] == "en_attente"


def test_ac_03_2_l_emprunteur_annule_sa_demande_en_attente_et_libere_le_creneau(
    client_bob: TestClient,
    client_carol: TestClient,
    reservation_en_attente: Reservation,
    item_velo,
) -> None:
    annulation = client_bob.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "annulee"}
    )
    nouvelle_demande = client_carol.post(
        "/reservations", json=_payload(item_velo.id, "2026-10-01", "2026-10-05")
    )

    assert annulation.status_code == 200
    assert annulation.json()["statut"] == "annulee"
    assert nouvelle_demande.status_code == 201


def test_ac_03_3_un_autre_emprunteur_ne_peut_pas_annuler_la_demande(
    client_carol: TestClient,
    reservation_en_attente: Reservation,
    db: Session,
) -> None:
    response = client_carol.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "annulee"}
    )

    assert response.status_code == 403
    db.refresh(reservation_en_attente)
    assert reservation_en_attente.statut == "en_attente"


@pytest.mark.parametrize("final_status", ["refusee", "annulee"])
def test_ac_03_4_une_demande_refusee_ou_annulee_ne_peut_pas_etre_retiree_a_nouveau(
    client_alice: TestClient,
    client_bob: TestClient,
    reservation_en_attente: Reservation,
    final_status: str,
) -> None:
    action_client = client_alice if final_status == "refusee" else client_bob
    action_client.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": final_status}
    )

    response = client_bob.patch(
        f"/reservations/{reservation_en_attente.id}", json={"statut": "annulee"}
    )

    assert response.status_code == 409
    assert client_bob.get(f"/reservations/{reservation_en_attente.id}").json()["statut"] == final_status


def test_annuler_une_reservation_active_conserve_la_regle_existante(
    client_bob: TestClient, avant_le_pret: date, reservation_active: Reservation
) -> None:
    response = client_bob.patch(
        f"/reservations/{reservation_active.id}", json={"statut": "annulee"}
    )

    assert response.status_code == 200
    assert response.json()["statut"] == "annulee"
