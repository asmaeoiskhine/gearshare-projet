import os
from datetime import date
from typing import Any

import httpx


class ApiError(Exception):
    """Erreur renvoyée par le backend, ou backend injoignable."""

    def __init__(
        self, status_code: int, detail: Any, reservations: list[dict[str, Any]] | None = None
    ) -> None:
        super().__init__(f"{status_code}: {detail}")
        self.status_code = status_code
        self.detail = detail
        # Ce qui empêche de supprimer son compte. Vide pour toutes les autres erreurs.
        self.reservations = reservations or []

    def messages(self) -> list[str]:
        """Transforme le `detail` de l'erreur en messages affichables.

        - erreur métier (404, 409...) : `detail` est une chaîne ;
        - erreur de validation FastAPI (422) : `detail` est une liste,
          une entrée par champ invalide, avec `loc` (le dernier élément est
          le nom du champ) et `msg`.
        """
        if isinstance(self.detail, list):
            messages = []
            for erreur in self.detail:
                champ = erreur.get("loc", ["?"])[-1]
                message = erreur.get("msg", "valeur invalide").removeprefix("Value error, ")
                # "body" : erreur qui porte sur l'ensemble du formulaire (ex. les deux dates)
                messages.append(message if champ == "body" else f"{champ} : {message}")
            return messages
        if self.detail:
            return [str(self.detail)]
        return ["Une erreur est survenue."]


class ApiClient:
    """Porte d'entrée unique du frontend vers l'API du backend."""

    def __init__(self, base_url: str, timeout: float = 10) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=timeout)

    def _send(self, method: str, url: str, *, token: str | None = None, **kwargs: Any) -> Any:
        # Le jeton est passé à CHAQUE appel, jamais rangé dans l'instance : `api_client`
        # est partagé par toutes les requêtes de tous les utilisateurs.
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = self._http.request(method, url, headers=headers, **kwargs)
        except httpx.RequestError as exc:
            raise ApiError(503, "Le service est momentanément indisponible.") from exc
        except httpx.InvalidURL as exc:
            # httpx refuse une adresse de plus de 65 000 caractères environ : c'est la saisie qui
            # est en cause, pas le backend.
            raise ApiError(422, "La saisie est trop longue.") from exc
        if response.is_error:
            try:
                corps = response.json()
            except ValueError:
                raise ApiError(response.status_code, response.text) from None
            raise ApiError(response.status_code, corps.get("detail"), corps.get("reservations"))
        return response.json() if response.content else None

    # --- authentification -------------------------------------------------

    def login(self, email: str, password: str) -> dict[str, Any]:
        # formulaire OAuth2 : data= (encodé comme un formulaire), pas json=
        return self._send("POST", "/auth/login", data={"username": email, "password": password})

    def register(self, email: str, password: str, display_name: str) -> dict[str, Any]:
        return self._send(
            "POST",
            "/auth/register",
            json={"email": email, "password": password, "display_name": display_name},
        )

    # --- mon compte -------------------------------------------------------

    def get_me(self, token: str | None) -> dict[str, Any]:
        return self._send("GET", "/auth/me", token=token)

    def change_password(
        self, token: str | None, current: str, new: str, confirmation: str
    ) -> None:
        self._send(
            "PUT",
            "/auth/me/password",
            token=token,
            json={
                "current_password": current,
                "new_password": new,
                "new_password_confirmation": confirmation,
            },
        )

    def change_email(self, token: str | None, email: str, current: str) -> dict[str, Any]:
        return self._send(
            "PUT",
            "/auth/me/email",
            token=token,
            json={"email": email, "current_password": current},
        )

    def change_display_name(self, token: str | None, display_name: str) -> dict[str, Any]:
        return self._send(
            "PUT", "/auth/me/display-name", token=token, json={"display_name": display_name}
        )

    def change_establishment(
        self, token: str | None, establishment: str | None
    ) -> dict[str, Any]:
        return self._send(
            "PUT",
            "/auth/me/establishment",
            token=token,
            json={"establishment": establishment},
        )

    def delete_account(self, token: str | None, current: str, confirmation: bool) -> None:
        self._send(
            "DELETE",
            "/auth/me",
            token=token,
            json={"current_password": current, "confirmation": confirmation},
        )

    def get_public_profile(self, user_id: int) -> dict[str, Any]:
        return self._send("GET", f"/users/{user_id}/profile")

    # --- items -----------------------------------------------------------

    def list_items(
        self, *, q: str | None = None, tri: str | None = None, skip: int = 0, limit: int = 20
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"skip": skip, "limit": limit}
        # Une valeur vide n'est pas envoyée : le backend refuserait un tri vide.
        if q:
            params["q"] = q
        if tri:
            params["tri"] = tri
        return self._send("GET", "/items", params=params)

    def get_item(self, item_id: int) -> dict[str, Any]:
        return self._send("GET", f"/items/{item_id}")

    def get_item_actions(self, token: str | None, item_id: int) -> dict[str, bool]:
        return self._send("GET", f"/items/{item_id}/actions", token=token)

    def create_item(self, token: str | None, data: dict[str, Any]) -> dict[str, Any]:
        return self._send("POST", "/items", token=token, json=data)

    # --- réservations ----------------------------------------------------

    def list_creneaux(self, token: str | None, item_id: int) -> list[dict[str, Any]]:
        return self._send("GET", f"/items/{item_id}/creneaux", token=token)

    def list_prets(self, token: str | None) -> list[dict[str, Any]]:
        return self._send("GET", "/reservations/prets", token=token)

    def list_emprunts(self, token: str | None) -> list[dict[str, Any]]:
        return self._send("GET", "/reservations/emprunts", token=token)

    def create_reservation(
        self, token: str | None, item_id: int, date_debut: date, date_fin: date
    ) -> dict[str, Any]:
        # token peut être None (visiteur non connecté) : c'est le backend qui répondra 401
        return self._send(
            "POST",
            "/reservations",
            token=token,
            json={
                "item_id": item_id,
                "date_debut": date_debut.isoformat(),
                "date_fin": date_fin.isoformat(),
            },
        )

    def change_reservation_statut(
        self, token: str | None, reservation_id: int, statut: str
    ) -> dict[str, Any]:
        # Annuler = PATCH /reservations/{id} avec le corps {"statut": "annulee"}
        return self._send(
            "PATCH", f"/reservations/{reservation_id}", token=token, json={"statut": statut}
        )

    def create_payment_checkout(self, token: str | None, reservation_id: int) -> dict[str, Any]:
        return self._send(
            "POST",
            f"/reservations/{reservation_id}/paiement",
            token=token,
        )

    # --- avis (feature avis) ------------------------------------------------

    def list_avis(self, item_id: int) -> list[dict[str, Any]]:
        # Public : pas de jeton
        return self._send("GET", f"/items/{item_id}/avis")

    def create_avis(
        self, token: str | None, reservation_id: int, note: int | str, commentaire: str | None
    ) -> dict[str, Any]:
        return self._send(
            "POST",
            f"/reservations/{reservation_id}/avis",
            token=token,
            json={"note": note, "commentaire": commentaire},
        )


api_client = ApiClient(base_url=os.environ["API_BASE_URL"])
