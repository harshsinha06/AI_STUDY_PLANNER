import os
import re

from pydantic import BaseModel, Field

from models.response import DayPlan, GeneratePlanResponse
from services.groq_service import GroqService, GroqServiceError
from utils.task_balancer import rebalance_plan_difficulties


class PlannerServiceError(Exception):
    """Raised when study plan generation or parsing fails."""


class TaskListResponse(BaseModel):
    tasks: list[str] = Field(default_factory=list)


class LLMPlanner:
    def __init__(self) -> None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise PlannerServiceError("Missing GROQ_API_KEY environment variable.")
        self.groq_service = GroqService()

    @staticmethod
    def _extract_days(goal: str) -> int | None:
        match = re.search(r"\b(\d+)\s*day(s)?\b", goal, flags=re.IGNORECASE)
        return int(match.group(1)) if match else None

    def _normalize_plan(self, data: GeneratePlanResponse, goal: str) -> GeneratePlanResponse:
        extracted_days = self._extract_days(goal)
        total_days = extracted_days if extracted_days is not None else data.total_days
        total_days = max(1, total_days)

        day_items = sorted(data.plan, key=lambda item: item.day)
        existing = {item.day for item in day_items}
        for day in range(1, total_days + 1):
            if day not in existing:
                day_items.append(
                    DayPlan(
                        day=day,
                        tasks=["Revision + practice questions for all listed subjects"],
                    )
                )

        day_items = sorted(day_items, key=lambda item: item.day)[:total_days]
        normalized = GeneratePlanResponse(
            total_days=total_days,
            subjects=data.subjects,
            plan=day_items,
        )
        return rebalance_plan_difficulties(normalized)

    def generate_study_plan(self, goal: str, max_retries: int = 3) -> GeneratePlanResponse:
        prompt_text = (
            "Create a day-wise study plan from this goal:\n"
            f"{goal}\n"
            "Return STRICT JSON only with this schema:\n"
            "{\n"
            '  "total_days": int,\n'
            '  "subjects": ["string"],\n'
            '  "plan": [{"day": int, "tasks": ["string"]}]\n'
            "}\n"
            "No markdown, no explanations."
        )

        try:
            payload = self.groq_service.generate_json_with_retries(
                prompt=prompt_text,
                max_retries=max_retries,
                system_prompt="You are an expert study planner.",
            )
            parsed = GeneratePlanResponse.model_validate(payload)
            return self._normalize_plan(parsed, goal)
        except (GroqServiceError, Exception) as exc:
            raise PlannerServiceError(
                f"Failed to generate a valid study plan after retries: {exc}"
            ) from exc

    def generate_advanced_topics(
        self, subjects: list[str], difficulty_level: int, count: int = 2
    ) -> list[str]:
        if not subjects or count <= 0:
            return []

        prompt = (
            "Generate advanced but concise study tasks.\n"
            "Return STRICT JSON only with schema: {\"tasks\": [\"string\"]}\n"
            f"Subjects: {', '.join(subjects)}\n"
            f"Difficulty level (1-5): {difficulty_level}\n"
            f"Number of tasks needed: {count}\n"
        )

        try:
            payload = self.groq_service.generate_json_with_retries(
                prompt=prompt,
                max_retries=3,
                system_prompt="You are an expert study planner.",
            )
            parsed = TaskListResponse.model_validate(payload)
            return parsed.tasks[:count]
        except Exception:
            return []

    def llm_assist_reorder_tasks(self, tasks: list[str], subjects: list[str]) -> list[str]:
        if len(tasks) <= 1:
            return tasks

        tasks_text = "\n".join(f"- {task}" for task in tasks)

        prompt = (
            "You are optimizing a study schedule.\n"
            "Reorder tasks for learning flow from fundamentals to advanced.\n"
            "Do not remove or invent tasks.\n"
            "Return STRICT JSON only with schema: {\"tasks\": [\"string\"]}\n"
            f"Subjects: {', '.join(subjects)}\n"
            f"Tasks:\n{tasks_text}\n"
        )

        try:
            payload = self.groq_service.generate_json_with_retries(
                prompt=prompt,
                max_retries=3,
                system_prompt="You are an expert study planner.",
            )
            parsed = TaskListResponse.model_validate(payload)
            reordered = parsed.tasks
            if sorted(reordered) != sorted(tasks):
                # Deterministic safety: keep original tasks if LLM altered set.
                return tasks
            return reordered
        except Exception:
            return tasks
