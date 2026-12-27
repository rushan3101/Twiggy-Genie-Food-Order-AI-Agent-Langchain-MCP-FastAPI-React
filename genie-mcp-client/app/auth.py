"""Authentication & session management for Twiggy Genie.

Strict architectural rule:
    Genie calls the Commerce API directly ONLY for authentication operations
    (`/api/auth/register`, `/api/auth/login`, `/api/profile`). Every commerce
    operation (search, menu, cart, preview, order, track, cancel, history)
    goes through the remote FastMCP server.

Security:
    - The Commerce API Bearer token is encrypted at rest in `agent.user_sessions`
      using a Fernet key derived from `SESSION_SECRET`.
    - Only an opaque signed `session_id` JWT is sent to clients in an HTTP-only
      cookie (or optional Bearer header for API clients).
    - The Commerce token is NEVER exposed to the LLM, prompts, or checkpoints.
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import UserSession, get_db


@dataclass(frozen=True)
class AuthenticatedSession:
    session_id: str
    user_id: str
    email: str
    commerce_token: str


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_fernet() -> Fernet:
    secret = get_settings().session_secret.encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(secret).digest())
    return Fernet(key)


def encrypt_token(raw_token: str) -> str:
    return _get_fernet().encrypt(raw_token.encode("utf-8")).decode("utf-8")


def decrypt_token(encrypted: str) -> str:
    try:
        return _get_fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stored session credentials are invalid. Please log in again.",
        )


def create_session_jwt(session_id: str, user_id: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sid": session_id,
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.session_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.session_secret, algorithm="HS256")


def decode_session_jwt(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.session_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Please log in again.",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session token.",
        )


def persist_session(
    db: Session,
    *,
    user_id: str,
    email: str,
    commerce_token: str,
) -> tuple[UserSession, str]:
    settings = get_settings()
    session_id = f"SES_{secrets.token_urlsafe(24)}"
    now = datetime.now(timezone.utc)
    row = UserSession(
        session_id=session_id,
        user_id=user_id,
        email=email,
        encrypted_commerce_token=encrypt_token(commerce_token),
        expires_at=now + timedelta(minutes=settings.session_expire_minutes),
        is_revoked=False,
        created_at=now,
    )
    db.add(row)
    db.commit()
    return row, create_session_jwt(session_id, user_id)


def set_session_cookie(response: Response, session_jwt: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.session_cookie_name,
        value=session_jwt,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.session_expire_minutes * 60,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(key=settings.session_cookie_name, path="/")


def _extract_session_jwt(request: Request) -> str | None:
    auth_header = request.headers.get("authorization", "")
    parts = auth_header.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    settings = get_settings()
    cookie_val = request.cookies.get(settings.session_cookie_name)
    if cookie_val:
        return cookie_val
    return None


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthenticatedSession:
    session_jwt = _extract_session_jwt(request)
    if not session_jwt:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    payload = decode_session_jwt(session_jwt)
    session_id = payload.get("sid")
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session payload.",
        )

    row = db.get(UserSession, session_id)
    if not row or row.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session not found or logged out. Please log in again.",
        )
    if _ensure_utc(row.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has expired. Please log in again.",
        )

    return AuthenticatedSession(
        session_id=row.session_id,
        user_id=row.user_id,
        email=row.email,
        commerce_token=decrypt_token(row.encrypted_commerce_token),
    )


class CommerceAuthClient:
    """HTTP client restricted STRICTLY to Commerce API authentication endpoints."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json_body: dict | None = None,
        bearer_token: str | None = None,
    ) -> dict:
        settings = get_settings()
        headers = {"Accept": "application/json"}
        if bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"

        try:
            async with httpx.AsyncClient(
                base_url=settings.normalized_commerce_url,
                timeout=settings.http_timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.request(method, path, json=json_body, headers=headers)
        except httpx.HTTPError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service (Commerce API) is currently unavailable.",
            )

        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", "Authentication request failed.")
            except ValueError:
                detail = "Authentication request failed."
            raise HTTPException(status_code=resp.status_code, detail=detail)

        return resp.json()

    async def register(self, payload: dict) -> dict:
        return await self._call("POST", "/api/auth/register", json_body=payload)

    async def login(self, payload: dict) -> dict:
        return await self._call("POST", "/api/auth/login", json_body=payload)

    async def get_profile(self, commerce_token: str) -> dict:
        return await self._call("GET", "/api/profile", bearer_token=commerce_token)

    async def update_profile(self, commerce_token: str, payload: dict) -> dict:
        return await self._call("PUT", "/api/profile", json_body=payload, bearer_token=commerce_token)


_auth_client = CommerceAuthClient()


def get_commerce_auth_client() -> CommerceAuthClient:
    return _auth_client


def set_commerce_auth_client(client: CommerceAuthClient) -> None:
    global _auth_client
    _auth_client = client
