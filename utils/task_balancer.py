from copy import deepcopy

from models.response import DayPlan, GeneratePlanResponse


def _classify_difficulty(task: str) -> str:
    text = task.lower()

    easy_keywords = (
        "basic",
        "basics",
        "intro",
        "introduction",
        "fundamental",
        "overview",
        "easy",
        "revision",
        "recap",
    )
    hard_keywords = (
        "advanced",
        "optimization",
        "dynamic programming",
        "dp",
        "graph",
        "shortest path",
        "concurrency",
        "hard",
        "complex",
        "backtracking",
    )

    if any(keyword in text for keyword in easy_keywords):
        return "easy"
    if any(keyword in text for keyword in hard_keywords):
        return "hard"
    return "medium"


def _pop_preferred(
    buckets: dict[str, list[str]],
    preferred: str,
) -> str | None:
    if buckets[preferred]:
        return buckets[preferred].pop(0)

    # Fallback: pick from any non-empty bucket.
    for level in ("easy", "medium", "hard"):
        if buckets[level]:
            return buckets[level].pop(0)
    return None


def rebalance_plan_difficulties(plan: GeneratePlanResponse) -> GeneratePlanResponse:
    """
    Re-distribute existing tasks (without adding/removing) to keep each day mixed.
    Target pattern rotates daily: easy/medium/hard, then medium/hard/easy, etc.
    """
    result = deepcopy(plan)
    ordered = sorted(result.plan, key=lambda item: item.day)

    buckets: dict[str, list[str]] = {"easy": [], "medium": [], "hard": []}
    capacities: list[int] = []
    for item in ordered:
        capacities.append(len(item.tasks))
        for task in item.tasks:
            buckets[_classify_difficulty(task)].append(task)

    if sum(capacities) == 0:
        return result

    cycle = ("easy", "medium", "hard")
    for day_idx, item in enumerate(ordered):
        new_tasks: list[str] = []
        for slot_idx in range(capacities[day_idx]):
            preferred = cycle[(day_idx + slot_idx) % 3]
            selected = _pop_preferred(buckets, preferred)
            if selected is not None:
                new_tasks.append(selected)
        item.tasks = new_tasks

    result.plan = [DayPlan(day=item.day, tasks=item.tasks) for item in ordered]
    return result
