from pathlib import Path

from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=BASE_DIR / "templates")

# Le backend renvoie un code, la page affiche un libellé.
templates.env.globals["LIBELLES_STATUT"] = {
    "a_venir": "à venir",
    "en_cours": "en cours",
    "a_cloturer": "à clôturer",
    "terminee": "terminée",
    "annulee": "annulée",
}
