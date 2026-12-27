from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.auth import (
    AuthenticatedSession,
    clear_session_cookie,
    get_commerce_auth_client,
    get_current_session,
    persist_session,
    set_session_cookie,
)
from app.database import UserSession, get_db
from app.schemas.auth import (
    AuthSessionOut,
    LoginRequest,
    RegisterRequest,
    UserMeOut,
    UserProfileUpdate,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthSessionOut, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    result = await get_commerce_auth_client().register(payload.model_dump())
    commerce_token = result.get("access_token") or result.get("token")
    user_id = result["user_id"]
    email = payload.email.strip().lower()

    _row, session_jwt = persist_session(
        db,
        user_id=user_id,
        email=email,
        commerce_token=commerce_token,
    )
    set_session_cookie(response, session_jwt)
    return AuthSessionOut(
        user_id=user_id,
        email=email,
        session_token=session_jwt,
        message="Registered and authenticated successfully.",
    )


@router.post("/login", response_model=AuthSessionOut)
async def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
):
    result = await get_commerce_auth_client().login(payload.model_dump())
    commerce_token = result.get("access_token") or result.get("token")
    user_id = result["user_id"]
    email = payload.email.strip().lower()

    _row, session_jwt = persist_session(
        db,
        user_id=user_id,
        email=email,
        commerce_token=commerce_token,
    )
    set_session_cookie(response, session_jwt)
    return AuthSessionOut(
        user_id=user_id,
        email=email,
        session_token=session_jwt,
        message="Logged in successfully.",
    )


@router.post("/logout")
def logout(
    response: Response,
    session: AuthenticatedSession = Depends(get_current_session),
    db: Session = Depends(get_db),
):
    row = db.get(UserSession, session.session_id)
    if row:
        row.is_revoked = True
        db.commit()
    clear_session_cookie(response)
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserMeOut)
async def get_me(session: AuthenticatedSession = Depends(get_current_session)):
    profile = await get_commerce_auth_client().get_profile(session.commerce_token)
    return UserMeOut(
        user_id=session.user_id,
        email=session.email,
        name=profile.get("name"),
        address=profile.get("address"),
        city=profile.get("city"),
        diet=profile.get("diet"),
        allergens=list(profile.get("allergens") or []),
        default_budget=profile.get("default_budget"),
    )


@router.put("/me", response_model=UserMeOut)
async def update_me(
    payload: UserProfileUpdate,
    session: AuthenticatedSession = Depends(get_current_session),
):
    updates = payload.model_dump(exclude_unset=True)
    profile = await get_commerce_auth_client().update_profile(session.commerce_token, updates)
    return UserMeOut(
        user_id=session.user_id,
        email=session.email,
        name=profile.get("name"),
        address=profile.get("address"),
        city=profile.get("city"),
        diet=profile.get("diet"),
        allergens=list(profile.get("allergens") or []),
        default_budget=profile.get("default_budget"),
    )
