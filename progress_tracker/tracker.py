from collections import Counter
from copy import deepcopy

from models.response import DayPlan, GeneratePlanResponse


class ProgressTracker:
    @staticmethod
    def _baseline_capacity(capacities: list[int]) -> int:
        positive = [value for value in capacities if value > 0]
        if not positive:
            return 1

        # Prefer the most common daily size (usually 2 in your plans).
        mode_value = Counter(positive).most_common(1)[0][0]
        return max(1, mode_value)

    @staticmethod
    def _ceil_div(a: int, b: int) -> int:
        return (a + b - 1) // b

    def recalculate_plan(
        self, active_plan: GeneratePlanResponse, completed_tasks: list[str], current_day: int
    ) -> GeneratePlanResponse:
        completed = {task.strip() for task in completed_tasks if task.strip()}
        day = max(1, current_day)
        result_plan = deepcopy(active_plan)
        ordered_plan = sorted(result_plan.plan, key=lambda item: item.day)

        carry_over: list[str] = []
        future_existing: dict[int, list[str]] = {}
        base_capacities: dict[int, int] = {}
        future_counts: dict[int, int] = {}

        for entry in ordered_plan:
            remaining = [task for task in entry.tasks if task not in completed]
            if entry.day <= day:
                # Any unfinished work up to current day should be carried forward.
                carry_over.extend(remaining)
                entry.tasks = []
            else:
                future_existing[entry.day] = remaining
                base_capacities[entry.day] = len(entry.tasks)
                future_counts[entry.day] = len(remaining)
                entry.tasks = []

        default_capacity = self._baseline_capacity(list(base_capacities.values()))

        overflow = list(carry_over)
        future_days = [entry for entry in ordered_plan if entry.day > day]
        remaining_future_counts = [future_counts.get(entry.day, 0) for entry in future_days]
        suffix_remaining: list[int] = [0] * len(future_days)
        running = 0
        for idx in range(len(future_days) - 1, -1, -1):
            suffix_remaining[idx] = running
            running += remaining_future_counts[idx]

        for idx, entry in enumerate(future_days):
            overflow.extend(future_existing.get(entry.day, []))
            remaining_days = len(future_days) - idx
            total_pending_from_here = len(overflow) + suffix_remaining[idx]

            # Keep capacity near baseline, but spread overflow across remaining days.
            even_target = self._ceil_div(total_pending_from_here, remaining_days)
            target = max(default_capacity, even_target)

            entry.tasks = overflow[:target]
            overflow = overflow[target:]

        if overflow:
            if future_days:
                # Deadline safety: keep leftover tasks in the last day rather than moving backward.
                future_days[-1].tasks.extend(overflow)
            else:
                # If reviewing the final day, attach remaining work to the final day.
                final_day = next(
                    (item for item in ordered_plan if item.day == result_plan.total_days),
                    None,
                )
                if final_day is not None:
                    final_day.tasks.extend(overflow)

        result_plan.plan = sorted(
            [item for item in ordered_plan if 1 <= item.day <= result_plan.total_days],
            key=lambda item: item.day,
        )

        present_days = {item.day for item in result_plan.plan}
        for day_number in range(1, result_plan.total_days + 1):
            if day_number not in present_days:
                result_plan.plan.append(DayPlan(day=day_number, tasks=[]))
        result_plan.plan = sorted(result_plan.plan, key=lambda item: item.day)

        return result_plan

    def recommend_next_task(
        self, active_plan: GeneratePlanResponse, completed_tasks: list[str], current_day: int
    ) -> str | None:
        completed = set(completed_tasks)
        day = max(1, current_day)

        for day_entry in sorted(active_plan.plan, key=lambda item: item.day):
            if day_entry.day < day:
                continue
            for task in day_entry.tasks:
                if task not in completed:
                    return task
        return None
