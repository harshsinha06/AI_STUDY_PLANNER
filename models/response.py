from pydantic import BaseModel, Field
from datetime import datetime


class DayPlan(BaseModel):
    day: int = Field(..., ge=1, description="Day number in the plan.")
    tasks: list[str] = Field(
        default_factory=list,
        description="List of study tasks for the day.",
    )


class GeneratePlanResponse(BaseModel):
    total_days: int = Field(..., ge=1)
    subjects: list[str] = Field(
        default_factory=list,
        description="Subjects extracted/planned for the study goal.",
    )
    plan: list[DayPlan] = Field(default_factory=list)


class UpdateProgressResponse(BaseModel):
    message: str = Field(..., min_length=1)
    recommendation: str | None = Field(
        default=None,
        description="Next best task to work on after update.",
    )
    updated_plan: GeneratePlanResponse
    completed_tasks: list[str] = Field(default_factory=list)


class GetPlanResponse(BaseModel):
    active_plan: GeneratePlanResponse
    completed_tasks: list[str] = Field(default_factory=list)
    recommendation: str | None = Field(
        default=None,
        description="Recommended next task from the current plan state.",
    )


class DailyReviewResponse(BaseModel):
    message: str = Field(..., min_length=1)
    difficulty_level: int = Field(..., ge=1, le=5)
    missed_tasks: list[str] = Field(default_factory=list)
    added_advanced_tasks: list[str] = Field(default_factory=list)
    updated_plan: GeneratePlanResponse
    recommendation: str | None = Field(default=None)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MessageResponse(BaseModel):
    message: str


class UserProfileResponse(BaseModel):
    email: str
    full_name: str | None = None
    whatsapp_number: str | None = None


class GoalSummary(BaseModel):
    plan_id: int
    goal: str
    created_at: datetime


class GoalsListResponse(BaseModel):
    goals: list[GoalSummary] = Field(default_factory=list)


class DeadlineItemResponse(BaseModel):
    title: str
    date: str
    days_left: int = Field(..., ge=0)


class CalendarImportResponse(BaseModel):
    message: str
    applied_horizon_days: int = Field(..., ge=1)
    deadlines: list[DeadlineItemResponse] = Field(default_factory=list)
    updated_plan: GeneratePlanResponse


class ReminderDeliveryResult(BaseModel):
    channel: str
    delivered: bool
    detail: str


class ReminderResponse(BaseModel):
    message: str
    sent: list[ReminderDeliveryResult] = Field(default_factory=list)
    reminder_text: str


class SubjectStat(BaseModel):
    subject: str
    completed: int = Field(default=0, ge=0)
    pending: int = Field(default=0, ge=0)


class MissedTrendItem(BaseModel):
    day: int = Field(..., ge=1)
    missed_tasks: int = Field(..., ge=0)


class AnalyticsResponse(BaseModel):
    completion_percent: float = Field(..., ge=0, le=100)
    streak_days: int = Field(..., ge=0)
    weak_subjects: list[str] = Field(default_factory=list)
    missed_task_trend: list[MissedTrendItem] = Field(default_factory=list)
    risk_score: float = Field(..., ge=0, le=100)
    risk_label: str
    recovery_plan: list[str] = Field(default_factory=list)
    subject_stats: list[SubjectStat] = Field(default_factory=list)


class TaskInsight(BaseModel):
    task: str
    priority: str
    estimated_minutes: int = Field(..., ge=10)
    focus_score: int = Field(..., ge=1, le=100)


class DayTaskInsights(BaseModel):
    day: int = Field(..., ge=1)
    tasks: list[TaskInsight] = Field(default_factory=list)


class TaskInsightsResponse(BaseModel):
    insights: list[DayTaskInsights] = Field(default_factory=list)
