from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from models.orm import StudyPlanORM
from models.response import GeneratePlanResponse


class StudyPlanRepository:
    def create(self, db: Session, user_id: int, goal: str, plan: GeneratePlanResponse) -> StudyPlanORM:
        row = StudyPlanORM(
            user_id=user_id,
            goal=goal,
            generated_plan=plan.model_dump(mode="json"),
            difficulty_level=1,
            adaptation_state={"miss_streak": 0, "early_streak": 0},
        )
        db.add(row)
        db.flush()
        return row

    def get_latest_by_user(self, db: Session, user_id: int) -> StudyPlanORM | None:
        return db.scalar(
            select(StudyPlanORM)
            .where(StudyPlanORM.user_id == user_id)
            .order_by(desc(StudyPlanORM.created_at))
            .limit(1)
        )

    def get_by_id_and_user(self, db: Session, user_id: int, plan_id: int) -> StudyPlanORM | None:
        return db.scalar(
            select(StudyPlanORM).where(
                StudyPlanORM.user_id == user_id,
                StudyPlanORM.id == plan_id,
            )
        )

    def list_by_user(self, db: Session, user_id: int, limit: int = 50) -> list[StudyPlanORM]:
        return db.scalars(
            select(StudyPlanORM)
            .where(StudyPlanORM.user_id == user_id)
            .order_by(desc(StudyPlanORM.created_at))
            .limit(limit)
        ).all()

    def update_generated_plan(
        self, db: Session, plan_row: StudyPlanORM, updated_plan: GeneratePlanResponse
    ) -> StudyPlanORM:
        plan_row.generated_plan = updated_plan.model_dump(mode="json")
        db.add(plan_row)
        db.flush()
        return plan_row

    def update_adaptation(
        self, db: Session, plan_row: StudyPlanORM, difficulty_level: int, adaptation_state: dict
    ) -> StudyPlanORM:
        plan_row.difficulty_level = difficulty_level
        plan_row.adaptation_state = adaptation_state
        db.add(plan_row)
        db.flush()
        return plan_row

    @staticmethod
    def to_response(plan_row: StudyPlanORM) -> GeneratePlanResponse:
        return GeneratePlanResponse.model_validate(plan_row.generated_plan)
