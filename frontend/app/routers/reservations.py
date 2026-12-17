from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse, Response

from app.api_client import ApiError, api_client
from app.demo import DEMO_USER_ID
from app.routers.items import render_detail

router = APIRouter()


@router.post("/items/{item_id}/reservations")
def reserver(
    request: Request,
    item_id: int,
    date_debut: Annotated[date, Form()],
    date_fin: Annotated[date, Form()],
) -> Response:
    try:
        # TODO séance 5 : l'emprunteur viendra du jeton
        api_client.create_reservation(item_id, DEMO_USER_ID, date_debut, date_fin)
    except ApiError as exc:
        # 409 (créneau pris, objet indisponible) et 422 (dates invalides) :
        # message sur le formulaire. Le reste part au gestionnaire global.
        if exc.status_code not in (409, 422):
            raise  # 404, 503... : le gestionnaire global s'en charge
        return render_detail(
            request,
            item_id,
            status_code=exc.status_code,
            erreurs=exc.messages(),
            saisie={"date_debut": date_debut, "date_fin": date_fin},
        )
    return RedirectResponse(f"/items/{item_id}?reservation=ok", status_code=303)


@router.post("/reservations/{reservation_id}")
def changer_statut(
    reservation_id: int,
    item_id: Annotated[int, Form()],
    statut: Annotated[str, Form()],
) -> Response:
    # Un formulaire HTML ne sait envoyer que GET ou POST : le frontend reçoit
    # un POST et appelle PATCH sur l'API. Il transmet le statut sans le juger :
    # c'est le backend qui décide si le changement est permis.
    try:
        api_client.change_reservation_statut(reservation_id, statut)
    except ApiError as exc:
        if exc.status_code != 409:
            raise
        return RedirectResponse(f"/items/{item_id}?annulation=deja", status_code=303)
    return RedirectResponse(f"/items/{item_id}?annulation=ok", status_code=303)
