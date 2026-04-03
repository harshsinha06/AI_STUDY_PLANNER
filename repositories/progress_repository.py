from sqlalchemy import select
from sqlalchemy.orm import Session

from models.orm import ProgressORM


class ProgressRepository:
    def upsert_day_progress(
        self,
        db: Session,
        user_id: int,
        study_plan_id: int,
        day: int,
        completed_tasks: list[str],
    ) -> ProgressORM:
        row = db.scalar(
            select(ProgressORM).where(
                ProgressORM.study_plan_id == study_plan_id,
                ProgressORM.day == day,
            )
        )

        cleaned = sorted({task.strip() for task in completed_tasks if task.strip()})
        if row:
            row.completed_tasks = cleaned
            db.add(row)
            db.flush()
            return row

        row = ProgressORM(
            user_id=user_id,
            study_plan_id=study_plan_id,
            day=day,
            completed_tasks=cleaned,
        )
        db.add(row)
        db.flush()
        return row

    def get_completed_tasks_for_plan(self, db: Session, study_plan_id: int) -> list[str]:
        rows = db.scalars(
            select(ProgressORM).where(ProgressORM.study_plan_id == study_plan_id)
        ).all()
        task_set: set[str] = set()
        for row in rows:
            task_set.update(row.completed_tasks or [])
        return sorted(task_set)

    def get_latest_day_for_plan(self, db: Session, study_plan_id: int) -> int:
        rows = db.scalars(
            select(ProgressORM.day).where(ProgressORM.study_plan_id == study_plan_id)
        ).all()
        return max(rows) if rows else 1

    def list_by_plan(self, db: Session, study_plan_id: int) -> list[ProgressORM]:
        return db.scalars(
            select(ProgressORM).where(ProgressORM.study_plan_id == study_plan_id)
        ).all()
