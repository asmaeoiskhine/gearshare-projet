"""Statut affiché et date du jour à Paris : des fonctions pures, testées sans base ni HTTP."""
from datetime import date, datetime, timezone

import pytest

from app.core import horloge
from app.core.horloge import date_a_paris, get_aujourdhui
from app.models import Reservation
from app.services.regles_reservation import statut_affiche


@pytest.mark.parametrize(
    ("statut", "aujourdhui", "attendu"),
    [
        ("active", date(2026, 8, 31), "a_venir"),     # veille du début
        ("active", date(2026, 9, 1), "en_cours"),     # jour du début
        ("active", date(2026, 9, 5), "en_cours"),     # jour de la fin
        ("active", date(2026, 9, 6), "a_cloturer"),   # lendemain de la fin
        ("terminee", date(2026, 8, 31), "terminee"),
        ("terminee", date(2026, 9, 3), "terminee"),
        ("terminee", date(2026, 9, 6), "terminee"),
        ("annulee", date(2026, 8, 31), "annulee"),
        ("annulee", date(2026, 9, 3), "annulee"),
        ("annulee", date(2026, 9, 6), "annulee"),
        # une demande ne change pas de statut avec le temps
        ("en_attente", date(2026, 8, 31), "en_attente"),
        ("en_attente", date(2026, 9, 6), "en_attente"),
        ("a_payer", date(2026, 8, 31), "a_payer"),
        ("a_payer", date(2026, 9, 6), "a_payer"),
        ("refusee", date(2026, 8, 31), "refusee"),
        ("refusee", date(2026, 9, 6), "refusee"),
    ],
)
def test_statut_affiche(statut: str, aujourdhui: date, attendu: str) -> None:
    reservation = Reservation(
        date_debut=date(2026, 9, 1), date_fin=date(2026, 9, 5), statut=statut
    )

    assert statut_affiche(reservation, aujourdhui) == attendu


@pytest.mark.parametrize(
    ("instant_utc", "attendu"),
    [
        (datetime(2026, 7, 14, 21, 59), date(2026, 7, 14)),  # été : 23 h 59 à Paris
        (datetime(2026, 7, 14, 22, 0), date(2026, 7, 15)),   # été : minuit à Paris
        (datetime(2026, 1, 14, 22, 59), date(2026, 1, 14)),  # hiver : 23 h 59 à Paris
        (datetime(2026, 1, 14, 23, 0), date(2026, 1, 15)),   # hiver : minuit à Paris
    ],
)
def test_date_a_paris(instant_utc: datetime, attendu: date) -> None:
    assert date_a_paris(instant_utc.replace(tzinfo=timezone.utc)) == attendu


def test_aujourdhui_est_la_date_de_paris_pas_celle_du_serveur(monkeypatch: pytest.MonkeyPatch) -> None:
    class HorlogeFixe(datetime):
        @classmethod
        def now(cls, tz=None):
            # 22 h 30 UTC le 14 juillet : il est déjà 0 h 30 le 15 à Paris
            return datetime(2026, 7, 14, 22, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(horloge, "datetime", HorlogeFixe)

    assert get_aujourdhui() == date(2026, 7, 15)
