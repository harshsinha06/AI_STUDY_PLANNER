from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from auth.auth_utils import create_access_token, hash_password, verify_password
from models.orm import UserORM
from repositories.user_repository import UserRepository


class AuthService:
    def __init__(self) -> None:
        self.user_repo = UserRepository()

    def signup(
        self,
        db: Session,
        email: str,
        password: str,
        full_name: str | None = None,
        whatsapp_number: str | None = None,
    ) -> dict[str, str]:
        existing = self.user_repo.get_by_email(db, email=email)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User already exists.",
            )

        hashed_password = hash_password(password)
        self.user_repo.create_user(
            db,
            email=email,
            hashed_password=hashed_password,
            full_name=full_name,
            whatsapp_number=whatsapp_number,
        )
        db.commit()
        return {"message": "Signup successful."}

    def login(self, db: Session, email: str, password: str) -> dict[str, str]:
        user = self.user_repo.get_by_email(db, email=email)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        if not verify_password(password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        token = create_access_token({"sub": str(user.id), "email": user.email})
        return {"access_token": token, "token_type": "bearer"}

    @staticmethod
    def user_identity(user: UserORM) -> int:
        return user.id

    def get_profile(self, user: UserORM) -> dict[str, str | None]:
        return {
            "email": user.email,
            "full_name": user.full_name,
            "whatsapp_number": user.whatsapp_number,
        }

    def update_profile(
        self,
        db: Session,
        user: UserORM,
        *,
        full_name: str | None = None,
        whatsapp_number: str | None = None,
    ) -> dict[str, str | None]:
        updated = self.user_repo.update_profile(
            db=db,
            user=user,
            full_name=full_name,
            whatsapp_number=whatsapp_number,
        )
        db.commit()
        return {
            "email": updated.email,
            "full_name": updated.full_name,
            "whatsapp_number": updated.whatsapp_number,
        }
