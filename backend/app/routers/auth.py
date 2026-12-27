from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.auth import (
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileOut,
    UserProfileUpdate,
)
from app.services import auth_service

router = APIRouter(prefix="/api", tags=["Auth & Profile"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    user, token = auth_service.register_user(db, payload)
    return TokenResponse(access_token=token, token=token, user_id=user.id)


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user, token = auth_service.login_user(db, payload)
    return TokenResponse(access_token=token, token=token, user_id=user.id)


@router.post("/eval/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def eval_token(payload: EvalTokenRequest, db: Session = Depends(get_db)):
    """Create a fresh evaluation user + profile and return a valid bearer token."""
    token = auth_service.create_eval_user_and_token(db, payload)
    return EvalTokenResponse(token=token)


@router.get("/profile", response_model=UserProfileOut)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.get_profile(db, current_user.id)


@router.put("/profile", response_model=UserProfileOut)
@router.patch("/profile", response_model=UserProfileOut)
def update_my_profile(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return auth_service.update_profile(db, current_user.id, payload)
