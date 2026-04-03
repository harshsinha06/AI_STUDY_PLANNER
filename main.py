from fastapi import Depends, FastAPI, HTTPException, Query
from dotenv import load_dotenv
from sqlalchemy.orm import Session

from agent.study_agent import StudyPlannerAgent
from auth.auth_router import router as auth_router
from auth.auth_utils import get_current_user
from db.init_db import init_db
from db.session import get_db
from models.orm import UserORM
from models.request import (
    DailyReviewRequest,
    GeneratePlanRequest,
    ImportDeadlinesRequest,
    ReminderRequest,
    UpdateProgressRequest,
)
from models.response import (
    AnalyticsResponse,
    CalendarImportResponse,
    DailyReviewResponse,
    GeneratePlanResponse,
    GetPlanResponse,
    GoalsListResponse,
    ReminderResponse,
    TaskInsightsResponse,
    UpdateProgressResponse,
)
from planner.llm_planner import PlannerServiceError
from services.product_features import build_daily_reminder_text, build_deadline_items, send_notifications

load_dotenv()


def _normalize_whatsapp_target(number: str | None) -> str | None:
    if not number:
        return None
    cleaned = number.strip()
    if not cleaned:
        return None
    if cleaned.startswith("whatsapp:"):
        return cleaned
    return f"whatsapp:{cleaned}"


app = FastAPI(
    title="AI Study Planner API",
    version="1.0.0",
    description="Agent-like backend that generates and adaptively updates study plans.",
)

study_agent = StudyPlannerAgent()
app.include_router(auth_router)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/generate-plan", response_model=GeneratePlanResponse)
def generate_plan(
    payload: GeneratePlanRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
) -> GeneratePlanResponse:
    try:
        return study_agent.generate_plan(db=db, user_id=current_user.id, goal=payload.goal)
    except PlannerServiceError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        # Prevent internal exceptions from leaking implementation details.
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while generating study plan.",
        ) from exc


@app.post("/update-progress", response_model=UpdateProgressResponse)
def update_progress(
    payload: UpdateProgressRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> UpdateProgressResponse:
    try:
        updated_plan, completed_tasks, recommendation = study_agent.update_progress(
            db=db,
            user_id=current_user.id,
            day=payload.day,
            completed_tasks=payload.completed_tasks,
            plan_id=plan_id,
        )
        return UpdateProgressResponse(
            message="Progress updated and plan recalculated.",
            recommendation=recommendation,
            updated_plan=updated_plan,
            completed_tasks=completed_tasks,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PlannerServiceError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while updating progress.",
        ) from exc


@app.post("/daily-review", response_model=DailyReviewResponse)
def daily_review(
    payload: DailyReviewRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> DailyReviewResponse:
    try:
        updated_plan, _, recommendation, missed_tasks, advanced_tasks = study_agent.daily_review(
            db=db,
            user_id=current_user.id,
            day=payload.day,
            completed_tasks=payload.completed_tasks,
            plan_id=plan_id,
        )
        _, _, _, difficulty_level = study_agent.get_plan(db=db, user_id=current_user.id)
        message = "Daily review completed with adaptive rebalancing."
        if missed_tasks:
            message = "Missed tasks were rescheduled into future days."
        elif advanced_tasks:
            message = "Great progress. Advanced tasks were added."

        return DailyReviewResponse(
            message=message,
            difficulty_level=difficulty_level,
            missed_tasks=missed_tasks,
            added_advanced_tasks=advanced_tasks,
            updated_plan=updated_plan,
            recommendation=recommendation,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PlannerServiceError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while processing daily review.",
        ) from exc


@app.get("/get-plan", response_model=GetPlanResponse)
def get_plan(
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> GetPlanResponse:
    try:
        active_plan, completed_tasks, recommendation, _ = study_agent.get_plan(
            db=db, user_id=current_user.id, plan_id=plan_id
        )
        return GetPlanResponse(
            active_plan=active_plan,
            completed_tasks=completed_tasks,
            recommendation=recommendation,
        )
    except PlannerServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while fetching plan.",
        ) from exc


@app.get("/goals", response_model=GoalsListResponse)
def list_goals(
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
) -> GoalsListResponse:
    try:
        goals = study_agent.list_goals(db=db, user_id=current_user.id)
        return GoalsListResponse(goals=goals)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while fetching goals.",
        ) from exc


@app.post("/calendar/import-deadlines", response_model=CalendarImportResponse)
def import_deadlines(
    payload: ImportDeadlinesRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> CalendarImportResponse:
    try:
        raw_deadlines = [item.model_dump(mode="json") for item in payload.deadlines]
        updated_plan, deadlines, horizon = study_agent.import_deadlines(
            db=db,
            user_id=current_user.id,
            deadlines=raw_deadlines,
            plan_id=plan_id,
        )
        return CalendarImportResponse(
            message="Deadlines imported and plan adjusted to nearest exam horizon.",
            applied_horizon_days=horizon,
            deadlines=build_deadline_items(deadlines),
            updated_plan=updated_plan,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except PlannerServiceError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while importing deadlines.",
        ) from exc


@app.get("/analytics", response_model=AnalyticsResponse)
def get_analytics(
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> AnalyticsResponse:
    try:
        return study_agent.get_analytics(db=db, user_id=current_user.id, plan_id=plan_id)
    except PlannerServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while fetching analytics.",
        ) from exc


@app.get("/task-insights", response_model=TaskInsightsResponse)
def get_task_insights(
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> TaskInsightsResponse:
    try:
        return study_agent.get_task_insights(db=db, user_id=current_user.id, plan_id=plan_id)
    except PlannerServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while fetching task insights.",
        ) from exc


@app.post("/reminders/send", response_model=ReminderResponse)
def send_reminders(
    payload: ReminderRequest,
    db: Session = Depends(get_db),
    current_user: UserORM = Depends(get_current_user),
    plan_id: int | None = Query(default=None),
) -> ReminderResponse:
    try:
        active_plan, _, _, _ = study_agent.get_plan(db=db, user_id=current_user.id, plan_id=plan_id)
        deadlines = study_agent.get_deadlines(db=db, user_id=current_user.id, plan_id=plan_id)
        reminder_text = payload.custom_message or build_daily_reminder_text(
            active_plan.model_dump(mode="json"), payload.day, deadlines
        )
        sent = send_notifications(
            user_email=current_user.email,
            channels=payload.channels,
            message=reminder_text,
            whatsapp_to=_normalize_whatsapp_target(current_user.whatsapp_number),
        )
        success_count = sum(1 for item in sent if item.delivered)
        return ReminderResponse(
            message=f"Reminder processed. Successful deliveries: {success_count}/{len(sent)}.",
            sent=sent,
            reminder_text=reminder_text,
        )
    except PlannerServiceError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Unexpected server error while sending reminders.",
        ) from exc
