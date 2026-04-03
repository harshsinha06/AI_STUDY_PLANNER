from pydantic import BaseModel, EmailStr, Field


class GeneratePlanRequest(BaseModel):
    goal: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="Study goal containing subjects/topics and timeline.",
        examples=["I have OS, DBMS, DSA exam in 20 days"],
    )


class UpdateProgressRequest(BaseModel):
    day: int = Field(..., ge=1, description="Current day number.")
    completed_tasks: list[str] = Field(
        default_factory=list,
        description="Tasks completed by the user on this day.",
    )


class DailyReviewRequest(BaseModel):
    day: int = Field(..., ge=1, description="Day being reviewed.")
    completed_tasks: list[str] = Field(
        default_factory=list,
        description="Tasks the user completed during the day.",
    )


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    whatsapp_number: str | None = Field(
        default=None,
        pattern=r"^\+?[1-9]\d{7,14}$",
        description="E.164 format, example: +919876543210",
    )


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class UserProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=255)
    whatsapp_number: str | None = Field(
        default=None,
        pattern=r"^\+?[1-9]\d{7,14}$",
        description="E.164 format, example: +919876543210",
    )


class DeadlineItemRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    date: str = Field(..., description="Date in YYYY-MM-DD format.")


class ImportDeadlinesRequest(BaseModel):
    deadlines: list[DeadlineItemRequest] = Field(default_factory=list)


class ReminderRequest(BaseModel):
    channels: list[str] = Field(
        default_factory=lambda: ["email"],
        description="Supported: email, telegram, whatsapp",
    )
    day: int | None = Field(default=None, ge=1)
    custom_message: str | None = Field(default=None, max_length=1000)
