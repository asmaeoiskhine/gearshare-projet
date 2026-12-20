import re
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.auth import Token, get_token
from app.templating import templates

router = APIRouter()

# Les tris que le backend accepte, et leur libellé. Sans tri : les plus récentes d'abord.
TRIS = {
    "prix_croissant": "Prix croissant",
    "prix_decroissant": "Prix décroissant",
    "meilleure_note": "Meilleure note",
}
ANNONCES_PAR_PAGE = 20
# Au-delà, le backend ne saurait pas sauter autant d'annonces.
PAGE_MAX = 1_000_000


def lire_page(texte: str) -> int:
    """Le numéro de page de l'adresse, ou 1 s'il est invalide (zéro, négatif, texte)."""
    if not re.fullmatch("[0-9]+", texte):
        return 1
    chiffres = texte.lstrip("0")
    # La longueur d'abord : Python refuse de convertir un nombre de plusieurs milliers de chiffres.
    if len(chiffres) > len(str(PAGE_MAX)):
        return PAGE_MAX
    return min(int(chiffres or "1"), PAGE_MAX)


def adresse_annonces(recherche: str, tri: str, page: int = 1) -> str:
    """L'adresse d'une page d'annonces. Les valeurs vides et la page 1 n'y figurent pas."""
    valeurs = {"q": recherche, "tri": tri, "page": page if page > 1 else ""}
    params = urlencode({nom: valeur for nom, valeur in valeurs.items() if valeur})
    return f"/items?{params}" if params else "/items"


@router.get("/items", response_class=HTMLResponse)
def list_items_page(
    request: Request, q: str = "", tri: str = "", page: str = "1"
) -> HTMLResponse:
    # `page` est lu comme un texte : avec un int, FastAPI répondrait 422 à « abc ».
    recherche = q.strip()
    if tri not in TRIS:
        tri = ""  # une adresse abîmée revient à l'ordre par défaut
    numero = lire_page(page)
    contexte: dict[str, Any] = {"saisie": q, "recherche": recherche, "tri": tri, "tris": TRIS}
    try:
        # Une annonce de plus que ce qu'on affiche : si elle existe, il y a une page suivante.
        items = api_client.list_items(
            q=recherche,
            tri=tri,
            skip=(numero - 1) * ANNONCES_PAR_PAGE,
            limit=ANNONCES_PAR_PAGE + 1,
        )
    except ApiError as exc:
        if exc.status_code != 422:
            raise  # le gestionnaire global s'en charge
        # Seule la recherche peut être refusée : les autres valeurs envoyées sont toujours valides.
        return templates.TemplateResponse(
            request, "items/list.html", {**contexte, "trop_longue": True}, status_code=422
        )
    if len(items) > ANNONCES_PAR_PAGE:
        contexte["suivant"] = adresse_annonces(recherche, tri, numero + 1)
    if numero > 1:
        contexte["precedent"] = adresse_annonces(recherche, tri, numero - 1)
        contexte["premiere_page"] = adresse_annonces(recherche, tri)
    return templates.TemplateResponse(
        request, "items/list.html", {**contexte, "items": items[:ANNONCES_PAR_PAGE]}
    )


# /items/new doit être déclarée AVANT /items/{item_id} :
# sinon FastAPI essaie de lire "new" comme un entier et répond 422.
@router.get("/items/new", response_class=HTMLResponse)
def new_item_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "items/form.html", {"saisie": {}})


@router.post("/items")
def create_item(
    request: Request,
    token: Token,
    titre: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    tarif_jour: Annotated[str, Form()] = "",
    # Une case non cochée n'envoie rien : la valeur par défaut évite un 422
    disponible: Annotated[bool, Form()] = False,
) -> Response:
    data = {
        "titre": titre,
        # un champ vide arrive comme "" : on le transmet comme une absence de description
        "description": description or None,
        # transmis tel quel : c'est le backend qui valide le nombre
        "tarif_jour": tarif_jour,
        "disponible": disponible,
    }
    try:
        item = api_client.create_item(token, data)
    except ApiError as exc:
        if exc.status_code != 422:
            raise  # le gestionnaire global s'en charge
        return templates.TemplateResponse(
            request,
            "items/form.html",
            {"erreurs": exc.messages(), "saisie": data},
            status_code=422,
        )
    return RedirectResponse(f"/items/{item['id']}", status_code=303)


def render_detail(
    request: Request, item_id: int, status_code: int = 200, **contexte: Any
) -> HTMLResponse:
    """Page de détail d'un item, avec ses avis et ses créneaux réservés.

    Utilisée par la route GET, et par les routes POST du router `reservations`
    quand il faut réafficher la page avec des messages d'erreur.
    """
    item = api_client.get_item(item_id)
    avis = api_client.list_avis(item_id)
    # Les créneaux ne sont visibles qu'une fois connecté (le backend exige un jeton).
    # Sans cookie, on n'appelle même pas l'API : un visiteur peut voir l'objet.
    token = get_token(request)
    creneaux = api_client.list_creneaux(token, item_id) if token else None
    # Un visiteur n'a pas de formulaire : la page lui propose de se connecter.
    peut_reserver = api_client.get_item_actions(token, item_id)["peut_reserver"] if token else False
    return templates.TemplateResponse(
        request,
        "items/detail.html",
        {
            "item": item,
            "avis": avis,
            "creneaux": creneaux,
            "peut_reserver": peut_reserver,
            **contexte,
        },
        status_code=status_code,
    )


@router.get("/items/{item_id}", response_class=HTMLResponse)
def item_detail_page(request: Request, item_id: int) -> HTMLResponse:
    return render_detail(request, item_id)
