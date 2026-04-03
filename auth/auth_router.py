from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from auth.auth_service import AuthService
from auth.auth_utils import get_current_user
from db.session import get_db
from models.orm import UserORM
from models.request import UserCreate, UserLogin, UserProfileUpdateRequest
from models.response import MessageResponse, TokenResponse, UserProfileResponse


router = APIRouter(prefix="/auth", tags=["auth"])
auth_service = AuthService()


@router.post("/signup", response_model=MessageResponse)
def signup(payload: UserCreate, db: Session = Depends(get_db)) -> MessageResponse:
    result = auth_service.signup(
        db=db,
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name,
        whatsapp_number=payload.whatsapp_number,
    )
    return MessageResponse(**result)


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)) -> TokenResponse:
    result = auth_service.login(db=db, email=payload.email, password=payload.password)
    return TokenResponse(**result)


@router.get("/profile", response_model=UserProfileResponse)
def get_profile(current_user: UserORM = Depends(get_current_user)) -> UserProfileResponse:
    result = auth_service.get_profile(current_user)
    return UserProfileResponse(**result)


@router.patch("/profile", response_model=UserProfileResponse)
def update_profile(
    payload: UserProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
) -> UserProfileResponse:
    result = auth_service.update_profile(
        db=db,
        user=current_user,
        full_name=payload.full_name,
        whatsapp_number=payload.whatsapp_number,
    )
    return UserProfileResponse(**result)
