from pathlib import Path

from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).parent

templates = Jinja2Templates(directory=BASE_DIR / "templates")

# Le backend renvoie un code, la page affiche un libellé.
templates.env.globals["LIBELLES_STATUT"] = {
    "en_attente": "En attente",
    "a_payer": "Paiement requis",
    "a_venir": "À venir",
    "en_cours": "En cours",
    "a_cloturer": "À clôturer",
    "refusee": "Refusée",
    "annulee": "Annulée",
    "terminee": "Terminée",
}
