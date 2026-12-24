"""Protection des operations sensibles et limitation de la taille des requetes."""

import secrets

from fastapi import Header, HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.config import settings


def require_admin(x_api_key: str | None = Header(default=None)) -> None:
    expected = settings.api_admin_token
    if expected is None:
        raise HTTPException(status_code=403, detail="Operation desactivee : API_ADMIN_TOKEN non configure.")
    if x_api_key is None or not secrets.compare_digest(
        x_api_key.encode(), expected.get_secret_value().encode()
    ):
        raise HTTPException(status_code=401, detail="En-tete X-API-Key absent ou invalide.")


class BodyLimitMiddleware:
    """Refuse (413) un corps trop gros, y compris sans en-tete Content-Length."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        limit = settings.max_body_bytes
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        messages: list[Message] = []
        size = int(declared) if declared.isdigit() else 0
        while size <= limit:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            size = max(size, sum(len(item.get("body", b"")) for item in messages))
            if not message.get("more_body", False):
                break
        if size > limit:
            response = JSONResponse({"detail": f"Requete trop volumineuse (limite : {limit} octets)."}, 413)
            await response(scope, receive, send)
            return
        pending = iter(messages)

        async def replay() -> Message:
            return next(pending, None) or await receive()

        await self.app(scope, replay, send)
