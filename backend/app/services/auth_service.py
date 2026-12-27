"""Authentication, password hashing, JWT tokens, and user profiles."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.user import User, UserProfile
from app.schemas.auth import (
    EvalTokenRequest,
    LoginRequest,
    RegisterRequest,
    UserProfileUpdate,
)
from app.services.validation_service import normalize_allergens


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: str, email: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def register_user(db: Session, payload: RegisterRequest) -> tuple[User, str]:
    email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_id = f"U_{uuid.uuid4().hex[:16]}"
    user = User(
        id=user_id,
        email=email,
        password_hash=hash_password(payload.password),
        is_eval_user=False,
    )
    profile = UserProfile(
        user_id=user_id,
        name=payload.name,
        address=payload.address,
        city=payload.city.strip(),
        lat=payload.lat,
        lng=payload.lng,
        diet=payload.diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.default_budget,
    )
    db.add(user)
    db.add(profile)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.email)
    return user, token


def login_user(db: Session, payload: LoginRequest) -> tuple[User, str]:
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user.id, user.email)
    return user, token


def create_eval_user_and_token(db: Session, payload: EvalTokenRequest) -> str:
    """Create a fresh ephemeral evaluation user + profile and return a bearer token."""
    uid = uuid.uuid4().hex
    user_id = f"EVAL_{uid[:16]}"
    email = f"eval_{uid}@twiggy-eval.local"
    random_secret = secrets.token_urlsafe(24)

    user = User(
        id=user_id,
        email=email,
        password_hash=hash_password(random_secret),
        is_eval_user=True,
    )
    profile = UserProfile(
        user_id=user_id,
        name="Eval User",
        address=f"{payload.city.strip()} (Eval Address)",
        city=payload.city.strip(),
        lat=None,
        lng=None,
        diet=payload.diet,
        allergens=normalize_allergens(payload.allergens),
        default_budget=payload.budget,
    )
    db.add(user)
    db.add(profile)
    db.commit()

    return create_access_token(user.id, user.email)


def get_profile(db: Session, user_id: str) -> UserProfile:
    profile = db.get(UserProfile, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found.",
        )
    return profile


def update_profile(db: Session, user_id: str, payload: UserProfileUpdate) -> UserProfile:
    profile = get_profile(db, user_id)
    updates = payload.model_dump(exclude_unset=True)
    if "allergens" in updates:
        updates["allergens"] = normalize_allergens(updates["allergens"])
    if "city" in updates and updates["city"] is not None:
        updates["city"] = updates["city"].strip()

    for field, value in updates.items():
        setattr(profile, field, value)

    db.commit()
    db.refresh(profile)
    return profile
