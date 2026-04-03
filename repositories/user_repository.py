import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from models.orm import UserORM


class UserRepository:
    def get_by_email(self, db: Session, email: str) -> UserORM | None:
        return db.scalar(select(UserORM).where(UserORM.email == email))

    def get_by_id(self, db: Session, user_id: int) -> UserORM | None:
        return db.scalar(select(UserORM).where(UserORM.id == user_id))

    def create_user(
        self,
        db: Session,
        email: str,
        hashed_password: str,
        full_name: str | None = None,
        whatsapp_number: str | None = None,
    ) -> UserORM:
        default_name = os.getenv("DEFAULT_USER_NAME", "Study Planner User")
        user = UserORM(
            email=email,
            hashed_password=hashed_password,
            full_name=full_name or default_name,
            whatsapp_number=whatsapp_number,
        )
        db.add(user)
        db.flush()
        return user

    def update_profile(
        self,
        db: Session,
        user: UserORM,
        *,
        full_name: str | None = None,
        whatsapp_number: str | None = None,
    ) -> UserORM:
        user.full_name = full_name
        user.whatsapp_number = whatsapp_number
        db.add(user)
        db.flush()
        return user
