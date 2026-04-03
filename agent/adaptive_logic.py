from copy import deepcopy

from models.response import DayPlan, GeneratePlanResponse


class AdaptiveReviewEngine:
    """
    Deterministic adaptation rules:
    - Missed tasks -> reduce difficulty and reschedule.
    - Early/full completion -> increase difficulty and allow advanced tasks.
    """

    @staticmethod
    def get_day_tasks(plan: GeneratePlanResponse, day: int) -> list[str]:
        for entry in plan.plan:
            if entry.day == day:
                return list(entry.tasks)
        return []

    @staticmethod
    def compute_missed_tasks(day_tasks: list[str], completed_tasks: list[str]) -> list[str]:
        completed_set = {task.strip() for task in completed_tasks if task.strip()}
        return [task for task in day_tasks if task not in completed_set]

    @staticmethod
    def update_difficulty_and_state(
        current_level: int, adaptation_state: dict | None, missed_tasks: list[str], day_tasks: list[str]
    ) -> tuple[int, dict]:
        state = deepcopy(adaptation_state or {})
        miss_streak = int(state.get("miss_streak", 0))
        early_streak = int(state.get("early_streak", 0))

        completed_all = bool(day_tasks) and len(missed_tasks) == 0
        if missed_tasks:
            miss_streak += 1
            early_streak = 0
        elif completed_all:
            early_streak += 1
            miss_streak = 0
        else:
            early_streak = 0
            miss_streak = 0

        new_level = current_level
        if miss_streak >= 2:
            new_level = max(1, current_level - 1)
            miss_streak = 0
        elif early_streak >= 2:
            new_level = min(5, current_level + 1)
            early_streak = 0

        state["miss_streak"] = miss_streak
        state["early_streak"] = early_streak
        return new_level, state

    @staticmethod
    def should_add_advanced_topics(day_tasks: list[str], missed_tasks: list[str], day: int, total_days: int) -> bool:
        completed_all = bool(day_tasks) and len(missed_tasks) == 0
        return completed_all and day < total_days

    @staticmethod
    def replace_future_tasks(
        plan: GeneratePlanResponse, day: int, reordered_future_tasks: list[str]
    ) -> GeneratePlanResponse:
        result = deepcopy(plan)
        future_days = [entry for entry in result.plan if entry.day > day]
        if not future_days:
            return result

        original_counts = [len(entry.tasks) for entry in future_days]
        if sum(original_counts) == 0:
            original_counts = [1 for _ in future_days]

        cursor = 0
        for idx, entry in enumerate(future_days):
            count = original_counts[idx]
            entry.tasks = reordered_future_tasks[cursor : cursor + count]
            cursor += count

        if cursor < len(reordered_future_tasks):
            future_days[-1].tasks.extend(reordered_future_tasks[cursor:])

        result.plan = sorted(result.plan, key=lambda item: item.day)
        return result

    @staticmethod
    def append_advanced_tasks(plan: GeneratePlanResponse, day: int, advanced_tasks: list[str]) -> GeneratePlanResponse:
        result = deepcopy(plan)
        if not advanced_tasks:
            return result

        future_days = [entry for entry in result.plan if entry.day > day]
        if not future_days:
            return result

        cursor = 0
        total_slots = len(future_days)
        while cursor < len(advanced_tasks):
            target = future_days[cursor % total_slots]
            target.tasks.append(advanced_tasks[cursor])
            cursor += 1

        result.plan = sorted(result.plan, key=lambda item: item.day)
        return result

    @staticmethod
    def flatten_future_tasks(plan: GeneratePlanResponse, day: int) -> list[str]:
        flat: list[str] = []
        for entry in sorted(plan.plan, key=lambda item: item.day):
            if entry.day > day:
                flat.extend(entry.tasks)
        return flat
