"""Request-scoped Bearer token authentication and ASGI middleware.

Extracts `Authorization: Bearer <token>` on every `/mcp` request, validates it
against the Commerce API (`GET /api/profile`), and stores it in a ContextVar
for the exact lifetime of that request. No global mutable token state is used.
"""

from contextvars import ContextVar

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.services.commerce_client import CommerceAPIError, get_commerce_client

_current_bearer_token: ContextVar[str | None] = ContextVar("current_bearer_token", default=None)


def get_current_token() -> str:
    """Return the authenticated Bearer token for the current MCP request."""
    token = _current_bearer_token.get()
    if not token:
        raise CommerceAPIError(
            status_code=401,
            detail="Missing authenticated Bearer token for this request.",
        )
    return token


def extract_bearer_token(headers: list[tuple[bytes, bytes]]) -> str | None:
    """Extract token from raw ASGI headers."""
    for raw_name, raw_value in headers:
        if raw_name.lower() == b"authorization":
            value = raw_value.decode("latin-1").strip()
            parts = value.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
                return parts[1].strip()
            return None
    return None


class BearerAuthMiddleware:
    """ASGI middleware protecting the `/mcp` endpoint with per-request Bearer auth."""

    def __init__(self, app: ASGIApp, protected_prefix: str = "/mcp") -> None:
        self.app = app
        self.protected_prefix = protected_prefix

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        method: str = scope.get("method", "").upper()

        # Allow health check and CORS preflight without authentication
        if method == "OPTIONS" or not (
            path == self.protected_prefix or path.startswith(self.protected_prefix + "/")
        ):
            await self.app(scope, receive, send)
            return

        token = extract_bearer_token(scope.get("headers", []))
        if not token:
            response = JSONResponse(
                status_code=401,
                content={
                    "error": "unauthorized",
                    "detail": "Missing or invalid Authorization header. Expected: 'Authorization: Bearer <USER_TOKEN>'.",
                },
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        # Verify token against the Commerce API (source of truth)
        client = get_commerce_client()
        try:
            await client.get_profile(token)
        except CommerceAPIError as exc:
            status_code = 401 if exc.status_code in (401, 403) else (502 if exc.status_code >= 500 else exc.status_code)
            headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
            response = JSONResponse(
                status_code=status_code,
                content={
                    "error": "authentication_failed" if status_code == 401 else "upstream_error",
                    "detail": exc.detail,
                },
                headers=headers,
            )
            await response(scope, receive, send)
            return

        reset_token = _current_bearer_token.set(token)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_bearer_token.reset(reset_token)
