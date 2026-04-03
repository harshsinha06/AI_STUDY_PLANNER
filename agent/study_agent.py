from sqlalchemy.orm import Session

from agent.adaptive_logic import AdaptiveReviewEngine
from models.orm import StudyPlanORM
from models.response import AnalyticsResponse, GeneratePlanResponse, GoalSummary, TaskInsightsResponse
from planner.llm_planner import LLMPlanner, PlannerServiceError
from progress_tracker.tracker import ProgressTracker
from repositories.progress_repository import ProgressRepository
from repositories.study_plan_repository import StudyPlanRepository
from services.product_features import (
    build_task_insights,
    compute_analytics,
    compute_deadline_horizon,
    get_deadlines_from_plan_row,
    rebalance_to_horizon,
)


class StudyPlannerAgent:
    """
    Logic-based agent that coordinates planning and progress tracking.
    Persists plan/progress through repository-backed storage.
    """

    def __init__(self) -> None:
        self._planner: LLMPlanner | None = None
        self._tracker = ProgressTracker()
        self._adaptive = AdaptiveReviewEngine()
        self._plans = StudyPlanRepository()
        self._progress = ProgressRepository()

    def _get_planner(self) -> LLMPlanner:
        if self._planner is None:
            self._planner = LLMPlanner()
        return self._planner

    def _get_latest_plan_row(self, db: Session, user_id: int, plan_id: int | None = None) -> StudyPlanORM:
        if plan_id is not None:
            plan_row = self._plans.get_by_id_and_user(db=db, user_id=user_id, plan_id=plan_id)
        else:
            plan_row = self._plans.get_latest_by_user(db=db, user_id=user_id)
        if not plan_row:
            raise PlannerServiceError("No active study plan found. Generate a plan first.")
        return plan_row

    def generate_plan(self, db: Session, user_id: int, goal: str) -> GeneratePlanResponse:
        planner = self._get_planner()
        generated_plan = planner.generate_study_plan(goal=goal)
        row = self._plans.create(db=db, user_id=user_id, goal=goal, plan=generated_plan)
        db.commit()
        db.refresh(row)
        return self._plans.to_response(row)

    def update_progress(
        self,
        db: Session,
        user_id: int,
        day: int,
        completed_tasks: list[str],
        plan_id: int | None = None,
    ) -> tuple[GeneratePlanResponse, list[str], str | None]:
        updated_plan, all_completed, recommendation, _, _ = self.daily_review(
            db=db,
            user_id=user_id,
            day=day,
            completed_tasks=completed_tasks,
            plan_id=plan_id,
        )
        return updated_plan, all_completed, recommendation

    def daily_review(
        self,
        db: Session,
        user_id: int,
        day: int,
        completed_tasks: list[str],
        plan_id: int | None = None,
    ) -> tuple[GeneratePlanResponse, list[str], str | None, list[str], list[str]]:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        current_plan = self._plans.to_response(plan_row)
        day_tasks = self._adaptive.get_day_tasks(current_plan, day)
        missed_tasks = self._adaptive.compute_missed_tasks(day_tasks, completed_tasks)

        self._progress.upsert_day_progress(
            db=db,
            user_id=user_id,
            study_plan_id=plan_row.id,
            day=day,
            completed_tasks=completed_tasks,
        )
        all_completed = self._progress.get_completed_tasks_for_plan(
            db=db, study_plan_id=plan_row.id
        )

        updated_plan = self._tracker.recalculate_plan(
            active_plan=current_plan, completed_tasks=all_completed, current_day=day
        )
        difficulty_level, adaptation_state = self._adaptive.update_difficulty_and_state(
            current_level=plan_row.difficulty_level or 1,
            adaptation_state=plan_row.adaptation_state or {},
            missed_tasks=missed_tasks,
            day_tasks=day_tasks,
        )
        history = adaptation_state.get("missed_history", []) if isinstance(adaptation_state, dict) else []
        if not isinstance(history, list):
            history = []
        history.append({"day": day, "missed_tasks": len(missed_tasks)})
        adaptation_state["missed_history"] = history[-30:]

        # Do not generate new tasks.
        advanced_tasks: list[str] = []
        # Keep forward-only deterministic balancing from ProgressTracker.
        # Avoid global future-day reordering which can pull far-future tasks earlier.

        self._plans.update_generated_plan(db=db, plan_row=plan_row, updated_plan=updated_plan)
        self._plans.update_adaptation(
            db=db,
            plan_row=plan_row,
            difficulty_level=difficulty_level,
            adaptation_state=adaptation_state,
        )
        db.commit()

        recommendation = self._tracker.recommend_next_task(
            active_plan=updated_plan, completed_tasks=all_completed, current_day=day
        )
        return updated_plan, all_completed, recommendation, missed_tasks, advanced_tasks

    def get_plan(
        self, db: Session, user_id: int, plan_id: int | None = None
    ) -> tuple[GeneratePlanResponse, list[str], str | None, int]:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        active_plan = self._plans.to_response(plan_row)
        completed_tasks = self._progress.get_completed_tasks_for_plan(
            db=db, study_plan_id=plan_row.id
        )
        latest_day = self._progress.get_latest_day_for_plan(db=db, study_plan_id=plan_row.id)
        recommendation = self._tracker.recommend_next_task(
            active_plan=active_plan, completed_tasks=completed_tasks, current_day=latest_day
        )
        return active_plan, completed_tasks, recommendation, plan_row.difficulty_level or 1

    def list_goals(self, db: Session, user_id: int) -> list[GoalSummary]:
        rows = self._plans.list_by_user(db=db, user_id=user_id, limit=100)
        return [
            GoalSummary(plan_id=row.id, goal=row.goal, created_at=row.created_at)
            for row in rows
        ]

    def import_deadlines(
        self,
        db: Session,
        user_id: int,
        deadlines: list[dict[str, str]],
        plan_id: int | None = None,
    ) -> tuple[GeneratePlanResponse, list[dict], int]:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        current_plan = self._plans.to_response(plan_row)
        adaptation_state = plan_row.adaptation_state or {}
        if not isinstance(adaptation_state, dict):
            adaptation_state = {}
        adaptation_state["deadlines"] = deadlines

        horizon = compute_deadline_horizon(deadlines=deadlines, fallback_days=current_plan.total_days)
        if horizon < current_plan.total_days:
            adjusted_payload = rebalance_to_horizon(
                plan_payload=current_plan.model_dump(mode="json"),
                horizon_days=horizon,
            )
            current_plan = GeneratePlanResponse.model_validate(adjusted_payload)
            self._plans.update_generated_plan(db=db, plan_row=plan_row, updated_plan=current_plan)

        self._plans.update_adaptation(
            db=db,
            plan_row=plan_row,
            difficulty_level=plan_row.difficulty_level or 1,
            adaptation_state=adaptation_state,
        )
        db.commit()
        return current_plan, deadlines, horizon

    def get_analytics(
        self, db: Session, user_id: int, plan_id: int | None = None
    ) -> AnalyticsResponse:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        active_plan = self._plans.to_response(plan_row)
        progress_rows = self._progress.list_by_plan(db=db, study_plan_id=plan_row.id)
        completed_by_day = {row.day: list(row.completed_tasks or []) for row in progress_rows}
        all_completed = self._progress.get_completed_tasks_for_plan(db=db, study_plan_id=plan_row.id)
        return compute_analytics(
            plan_payload=active_plan.model_dump(mode="json"),
            completed_tasks=all_completed,
            completed_by_day=completed_by_day,
            adaptation_state=plan_row.adaptation_state or {},
        )

    def get_task_insights(
        self, db: Session, user_id: int, plan_id: int | None = None
    ) -> TaskInsightsResponse:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        active_plan = self._plans.to_response(plan_row)
        return build_task_insights(active_plan.model_dump(mode="json"))

    def get_deadlines(self, db: Session, user_id: int, plan_id: int | None = None) -> list[dict]:
        plan_row = self._get_latest_plan_row(db=db, user_id=user_id, plan_id=plan_id)
        return get_deadlines_from_plan_row(plan_row)
