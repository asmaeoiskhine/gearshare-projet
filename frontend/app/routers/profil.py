from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.api_client import api_client
from app.templating import templates

router = APIRouter()


@router.get("/profils/{user_id}", response_class=HTMLResponse)
def profil_public_page(request: Request, user_id: int) -> HTMLResponse:
    profil = api_client.get_public_profile(user_id)
    return templates.TemplateResponse(request, "profil.html", {"profil": profil})
