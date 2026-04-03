import os
import smtplib
from collections import defaultdict
from datetime import date, datetime
from email.message import EmailMessage

import requests

from models.orm import StudyPlanORM
from services.mcp_whatsapp import MCPWhatsAppClient, MCPWhatsAppError
from models.response import (
    AnalyticsResponse,
    DeadlineItemResponse,
    DayTaskInsights,
    MissedTrendItem,
    ReminderDeliveryResult,
    SubjectStat,
    TaskInsight,
    TaskInsightsResponse,
)


def _parse_subject(task: str, known_subjects: list[str]) -> str:
    if "-" in task:
        return task.split("-", 1)[0].strip()
    lowered = task.lower()
    for subject in known_subjects:
        if subject.lower() in lowered:
            return subject
    return "General"


def _classify_difficulty(task: str) -> str:
    text = task.lower()
    easy_keywords = ("intro", "introduction", "basic", "fundamental", "revision", "recap")
    hard_keywords = (
        "advanced",
        "optimization",
        "dynamic programming",
        "dp",
        "graph",
        "backtracking",
        "complex",
    )
    if any(token in text for token in hard_keywords):
        return "hard"
    if any(token in text for token in easy_keywords):
        return "easy"
    return "medium"


def build_task_insights(plan_payload: dict) -> TaskInsightsResponse:
    insights: list[DayTaskInsights] = []
    for day_item in sorted(plan_payload.get("plan", []), key=lambda d: d.get("day", 1)):
        day = int(day_item.get("day", 1))
        tasks = day_item.get("tasks", []) or []
        enriched: list[TaskInsight] = []
        for task in tasks:
            difficulty = _classify_difficulty(task)
            if difficulty == "easy":
                priority = "low"
                minutes = 40
                focus = 45
            elif difficulty == "hard":
                priority = "high"
                minutes = 90
                focus = 85
            else:
                priority = "medium"
                minutes = 60
                focus = 65
            enriched.append(
                TaskInsight(
                    task=task,
                    priority=priority,
                    estimated_minutes=minutes,
                    focus_score=focus,
                )
            )
        insights.append(DayTaskInsights(day=day, tasks=enriched))
    return TaskInsightsResponse(insights=insights)


def build_deadline_items(deadlines: list[dict]) -> list[DeadlineItemResponse]:
    today = date.today()
    items: list[DeadlineItemResponse] = []
    for item in deadlines:
        raw_date = str(item.get("date", "")).strip()
        title = str(item.get("title", "Exam")).strip() or "Exam"
        parsed = datetime.strptime(raw_date, "%Y-%m-%d").date()
        items.append(
            DeadlineItemResponse(
                title=title,
                date=raw_date,
                days_left=max(0, (parsed - today).days),
            )
        )
    return sorted(items, key=lambda d: d.days_left)


def compute_deadline_horizon(deadlines: list[dict], fallback_days: int) -> int:
    today = date.today()
    nearest: int | None = None
    for item in deadlines:
        parsed = datetime.strptime(str(item["date"]), "%Y-%m-%d").date()
        days_left = max(1, (parsed - today).days)
        if nearest is None or days_left < nearest:
            nearest = days_left
    if nearest is None:
        return fallback_days
    return max(1, min(fallback_days, nearest))


def rebalance_to_horizon(plan_payload: dict, horizon_days: int) -> dict:
    original_total_days = int(plan_payload.get("total_days", horizon_days))
    horizon = max(1, min(original_total_days, horizon_days))
    copied = {
        "total_days": horizon,
        "subjects": list(plan_payload.get("subjects", [])),
        "plan": sorted(plan_payload.get("plan", []), key=lambda d: d.get("day", 1)),
    }
    flattened: list[str] = []
    for day_item in copied["plan"]:
        flattened.extend(day_item.get("tasks", []) or [])

    if original_total_days <= 0:
        return copied

    slots = horizon
    per_day = (len(flattened) + slots - 1) // slots if slots else len(flattened)
    per_day = max(1, per_day) if flattened else 0

    new_plan: list[dict] = []
    cursor = 0
    for day in range(1, horizon + 1):
        if per_day > 0:
            tasks = flattened[cursor : cursor + per_day]
            cursor += per_day
        else:
            tasks = []
        new_plan.append({"day": day, "tasks": tasks})

    if cursor < len(flattened):
        new_plan[horizon - 1]["tasks"].extend(flattened[cursor:])

    copied["plan"] = new_plan
    return copied


def compute_analytics(
    plan_payload: dict,
    completed_tasks: list[str],
    completed_by_day: dict[int, list[str]],
    adaptation_state: dict,
) -> AnalyticsResponse:
    completed_set = {task.strip() for task in completed_tasks if task.strip()}
    pending_tasks: list[str] = []
    all_tasks: list[str] = []
    subjects = list(plan_payload.get("subjects", []))
    for day_item in plan_payload.get("plan", []):
        day_tasks = day_item.get("tasks", []) or []
        for task in day_tasks:
            all_tasks.append(task)
            if task not in completed_set:
                pending_tasks.append(task)
    all_task_set = set(all_tasks) | completed_set
    total_count = max(1, len(all_task_set))
    completion_percent = round((len(completed_set) / total_count) * 100, 2)

    # Streak based on contiguous reviewed days with at least one completion.
    streak = 0
    if completed_by_day:
        for day in sorted(completed_by_day.keys(), reverse=True):
            if completed_by_day.get(day):
                streak += 1
            else:
                break

    subject_completed: dict[str, int] = defaultdict(int)
    subject_pending: dict[str, int] = defaultdict(int)
    for task in completed_set:
        subject_completed[_parse_subject(task, subjects)] += 1
    for task in pending_tasks:
        subject_pending[_parse_subject(task, subjects)] += 1

    subject_stats: list[SubjectStat] = []
    subject_keys = sorted(set(subject_completed.keys()) | set(subject_pending.keys()))
    for subject in subject_keys:
        subject_stats.append(
            SubjectStat(
                subject=subject,
                completed=subject_completed.get(subject, 0),
                pending=subject_pending.get(subject, 0),
            )
        )

    weak_subjects = [
        stat.subject for stat in sorted(subject_stats, key=lambda s: (s.pending - s.completed), reverse=True)
        if stat.pending > stat.completed
    ][:3]

    missed_history = adaptation_state.get("missed_history", []) if isinstance(adaptation_state, dict) else []
    missed_trend = [
        MissedTrendItem(day=int(item.get("day", 1)), missed_tasks=max(0, int(item.get("missed_tasks", 0))))
        for item in missed_history[-10:]
    ]

    remaining_days = max(1, sum(1 for d in plan_payload.get("plan", []) if (d.get("tasks") or [])))
    pending_count = len(pending_tasks)
    load_factor = min(100.0, (pending_count / remaining_days) * 20.0)
    miss_streak = int(adaptation_state.get("miss_streak", 0)) if isinstance(adaptation_state, dict) else 0
    risk_score = max(0.0, min(100.0, round(0.6 * load_factor + 8 * miss_streak + (100 - completion_percent) * 0.25, 2)))

    if risk_score >= 70:
        risk_label = "high"
    elif risk_score >= 40:
        risk_label = "medium"
    else:
        risk_label = "low"

    recovery_plan = [
        "Complete the top priority pending task first each day.",
        "Reserve one daily 30-minute buffer for carry-over tasks.",
        "Review weak subjects every alternate day.",
    ]
    if risk_label == "high":
        recovery_plan.insert(0, "Do a 2-task catch-up block for the next 3 days.")

    return AnalyticsResponse(
        completion_percent=completion_percent,
        streak_days=streak,
        weak_subjects=weak_subjects,
        missed_task_trend=missed_trend,
        risk_score=risk_score,
        risk_label=risk_label,
        recovery_plan=recovery_plan,
        subject_stats=subject_stats,
    )


def build_daily_reminder_text(plan_payload: dict, day: int | None, deadlines: list[dict]) -> str:
    plan_days = sorted(plan_payload.get("plan", []), key=lambda d: d.get("day", 1))
    target_day = day or (plan_days[0].get("day", 1) if plan_days else 1)
    tasks_for_day: list[str] = []
    for day_item in plan_days:
        if int(day_item.get("day", 0)) == target_day:
            tasks_for_day = list(day_item.get("tasks", []) or [])
            break

    lines = [f"Study Planner Reminder - Day {target_day}"]
    if tasks_for_day:
        lines.append("Today's tasks:")
        lines.extend(f"- {task}" for task in tasks_for_day[:5])
    else:
        lines.append("All tasks for today are completed.")

    if deadlines:
        nearest = build_deadline_items(deadlines)[0]
        lines.append(
            f"Nearest deadline: {nearest.title} on {nearest.date} ({nearest.days_left} day(s) left)."
        )
    return "\n".join(lines)


def send_notifications(
    user_email: str,
    channels: list[str],
    message: str,
    whatsapp_to: str | None = None,
) -> list[ReminderDeliveryResult]:
    results: list[ReminderDeliveryResult] = []
    normalized = [channel.strip().lower() for channel in channels if channel.strip()]
    for channel in normalized:
        if channel == "email":
            results.append(_send_email(user_email=user_email, message=message))
        elif channel == "telegram":
            results.append(_send_telegram(message=message))
        elif channel == "whatsapp":
            results.append(_send_whatsapp(message=message, to_number=whatsapp_to))
        else:
            results.append(
                ReminderDeliveryResult(
                    channel=channel,
                    delivered=False,
                    detail="Unsupported channel.",
                )
            )
    return results


def _send_email(user_email: str, message: str) -> ReminderDeliveryResult:
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SMTP_SENDER", smtp_user or "noreply@example.com")
    if not (smtp_host and smtp_user and smtp_password):
        return ReminderDeliveryResult(
            channel="email",
            delivered=False,
            detail="SMTP not configured. Set SMTP_HOST/SMTP_USER/SMTP_PASSWORD.",
        )
    try:
        msg = EmailMessage()
        msg["Subject"] = "AI Study Planner Reminder"
        msg["From"] = sender_email
        msg["To"] = user_email
        msg.set_content(message)
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
        return ReminderDeliveryResult(channel="email", delivered=True, detail="Email sent.")
    except Exception as exc:  # pragma: no cover - network side effect
        return ReminderDeliveryResult(channel="email", delivered=False, detail=str(exc))


def _send_telegram(message: str) -> ReminderDeliveryResult:
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not (bot_token and chat_id):
        return ReminderDeliveryResult(
            channel="telegram",
            delivered=False,
            detail="Telegram not configured. Set TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID.",
        )
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=10,
        )
        if response.ok:
            return ReminderDeliveryResult(channel="telegram", delivered=True, detail="Telegram sent.")
        return ReminderDeliveryResult(
            channel="telegram",
            delivered=False,
            detail=f"Telegram API error: {response.status_code}",
        )
    except Exception as exc:  # pragma: no cover - network side effect
        return ReminderDeliveryResult(channel="telegram", delivered=False, detail=str(exc))


def _send_whatsapp(message: str, to_number: str | None = None) -> ReminderDeliveryResult:
    mcp_url = os.getenv("MCP_WHATSAPP_SERVER_URL", "").strip()
    if mcp_url:
        try:
            client = MCPWhatsAppClient()
            detail = client.send_message(message=message, to_number=to_number)
            return ReminderDeliveryResult(channel="whatsapp", delivered=True, detail=detail)
        except (MCPWhatsAppError, requests.RequestException, ValueError) as exc:
            return ReminderDeliveryResult(
                channel="whatsapp",
                delivered=False,
                detail=f"MCP WhatsApp failed: {exc}",
            )

    # Fallback: direct Twilio integration.
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    from_whatsapp = os.getenv("TWILIO_WHATSAPP_FROM")
    to_whatsapp = (to_number or os.getenv("TWILIO_WHATSAPP_TO", "")).strip()
    if not (account_sid and auth_token and from_whatsapp and to_whatsapp):
        return ReminderDeliveryResult(
            channel="whatsapp",
            delivered=False,
            detail=(
                "WhatsApp not configured. Set TWILIO_ACCOUNT_SID/TWILIO_AUTH_TOKEN/"
                "TWILIO_WHATSAPP_FROM/TWILIO_WHATSAPP_TO."
            ),
        )
    try:
        response = requests.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
            data={
                "From": from_whatsapp,
                "To": to_whatsapp,
                "Body": message,
            },
            auth=(account_sid, auth_token),
            timeout=10,
        )
        if response.ok:
            return ReminderDeliveryResult(channel="whatsapp", delivered=True, detail="WhatsApp sent.")
        return ReminderDeliveryResult(
            channel="whatsapp",
            delivered=False,
            detail=f"Twilio API error: {response.status_code}",
        )
    except Exception as exc:  # pragma: no cover - network side effect
        return ReminderDeliveryResult(channel="whatsapp", delivered=False, detail=str(exc))


def get_deadlines_from_plan_row(plan_row: StudyPlanORM) -> list[dict]:
    state = plan_row.adaptation_state or {}
    if not isinstance(state, dict):
        return []
    deadlines = state.get("deadlines", [])
    return deadlines if isinstance(deadlines, list) else []
