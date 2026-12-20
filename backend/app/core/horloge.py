"""La date du jour de GearShare : celle de Paris, quelle que soit l'heure du serveur."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")


def date_a_paris(instant: datetime) -> date:
    """La date qu'il est à Paris à cet instant (avec fuseau)."""
    return instant.astimezone(PARIS).date()


def get_aujourdhui() -> date:
    # Dépendance FastAPI : les tests la remplacent pour fixer la date.
    return date_a_paris(datetime.now(timezone.utc))
