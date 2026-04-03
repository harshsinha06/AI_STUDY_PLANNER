from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db.base import Base


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    whatsapp_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # Kept optional for backward compatibility with existing local SQLite data.
    full_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    study_plans: Mapped[list["StudyPlanORM"]] = relationship(back_populates="user")
    progress_entries: Mapped[list["ProgressORM"]] = relationship(back_populates="user")


class StudyPlanORM(Base):
    __tablename__ = "study_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    goal: Mapped[str] = mapped_column(Text)
    generated_plan: Mapped[dict] = mapped_column(JSON)
    difficulty_level: Mapped[int] = mapped_column(Integer, default=1)
    adaptation_state: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["UserORM"] = relationship(back_populates="study_plans")
    progress_entries: Mapped[list["ProgressORM"]] = relationship(
        back_populates="study_plan", cascade="all, delete-orphan"
    )


class ProgressORM(Base):
    __tablename__ = "progress"
    __table_args__ = (UniqueConstraint("study_plan_id", "day", name="uq_study_plan_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    study_plan_id: Mapped[int] = mapped_column(ForeignKey("study_plans.id"), index=True)
    day: Mapped[int] = mapped_column(Integer, index=True)
    completed_tasks: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["UserORM"] = relationship(back_populates="progress_entries")
    study_plan: Mapped["StudyPlanORM"] = relationship(back_populates="progress_entries")
