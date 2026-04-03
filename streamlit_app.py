import os
from datetime import datetime
from typing import Any

import requests
import streamlit as st


DEFAULT_BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")


def _init_state() -> None:
    st.session_state.setdefault("backend_url", DEFAULT_BACKEND_URL)
    st.session_state.setdefault("goal_input", "")
    st.session_state.setdefault("plan_data", None)
    st.session_state.setdefault("completed_tasks", [])
    st.session_state.setdefault("recommendation", None)
    st.session_state.setdefault("difficulty_level", None)
    st.session_state.setdefault("message", None)
    st.session_state.setdefault("auth_token", None)
    st.session_state.setdefault("auth_email", "")
    st.session_state.setdefault("auth_password", "")
    st.session_state.setdefault("auth_full_name", "")
    st.session_state.setdefault("auth_whatsapp_number", "")
    st.session_state.setdefault("goals_list", [])
    st.session_state.setdefault("selected_plan_id", None)
    st.session_state.setdefault("analytics_data", None)
    st.session_state.setdefault("task_insights_data", None)
    st.session_state.setdefault("deadline_preview", [])
    st.session_state.setdefault("reminder_result", None)
    st.session_state.setdefault("profile_data", None)


def _auth_headers(token: str | None) -> dict[str, str]:
    if not token:
        return {}
    return {"Authorization": f"Bearer {token}"}


def _api_post(url: str, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
    response = requests.post(url, json=payload, headers=_auth_headers(token), timeout=60)
    response.raise_for_status()
    return response.json()


def _api_get(url: str, token: str | None = None) -> dict[str, Any]:
    response = requests.get(url, headers=_auth_headers(token), timeout=30)
    response.raise_for_status()
    return response.json()


def _api_patch(url: str, payload: dict[str, Any], token: str | None = None) -> dict[str, Any]:
    response = requests.patch(url, json=payload, headers=_auth_headers(token), timeout=30)
    response.raise_for_status()
    return response.json()


def _plan_query_suffix() -> str:
    selected_plan_id = st.session_state.get("selected_plan_id")
    if selected_plan_id is None:
        return ""
    return f"?plan_id={selected_plan_id}"


def _selected_goal_title() -> str:
    selected_plan_id = st.session_state.get("selected_plan_id")
    goals = st.session_state.get("goals_list", [])
    if selected_plan_id is not None:
        for goal in goals:
            if goal.get("plan_id") == selected_plan_id:
                return str(goal.get("goal", "")).strip() or "Study Goal"

    goal_input = st.session_state.get("goal_input", "").strip()
    if goal_input:
        return goal_input
    return "Study Goal"


def _format_request_error(exc: requests.RequestException) -> str:
    if isinstance(exc, requests.HTTPError) and exc.response is not None:
        try:
            payload = exc.response.json()
            detail = payload.get("detail")
            if detail:
                return f"{exc.response.status_code}: {detail}"
        except ValueError:
            pass
        return f"{exc.response.status_code}: {exc.response.text}"
    return str(exc)


def _render_plan(plan_data: dict[str, Any] | None) -> None:
    if not plan_data:
        st.info("No plan loaded yet. Generate a study plan to begin.")
        return

    subjects = plan_data.get("subjects", [])
    total_days = plan_data.get("total_days", 0)
    plan_items = plan_data.get("plan", [])

    st.subheader("Study Plan")
    if subjects:
        st.caption(f"Subjects: {', '.join(subjects)}")
    st.caption(f"Total days: {total_days}")

    for day_entry in plan_items:
        day_number = day_entry.get("day")
        tasks = day_entry.get("tasks", [])
        with st.expander(f"Day {day_number}", expanded=False):
            if tasks:
                for task in tasks:
                    st.markdown(f"- {task}")
            else:
                st.write("All tasks completed.")


def _load_latest_plan() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_get(
        f"{backend_url}/get-plan{_plan_query_suffix()}",
        token=st.session_state.get("auth_token"),
    )

    st.session_state["plan_data"] = payload.get("active_plan")
    st.session_state["completed_tasks"] = payload.get("completed_tasks", [])
    st.session_state["recommendation"] = payload.get("recommendation")


def _load_goals() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_get(f"{backend_url}/goals", token=st.session_state.get("auth_token"))
    st.session_state["goals_list"] = payload.get("goals", [])


def _generate_plan() -> None:
    goal = st.session_state["goal_input"].strip()
    if not goal:
        st.warning("Please enter your study goal first.")
        return

    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_post(
        f"{backend_url}/generate-plan",
        {"goal": goal},
        token=st.session_state.get("auth_token"),
    )
    st.session_state["plan_data"] = payload
    st.session_state["message"] = "Plan generated successfully."
    st.session_state["completed_tasks"] = []
    st.session_state["recommendation"] = None
    st.session_state["difficulty_level"] = None
    st.session_state["selected_plan_id"] = None

    # Sync with backend state immediately (includes recommendation if available).
    try:
        _load_goals()
        _load_latest_plan()
    except requests.RequestException:
        pass


def _generate_plan_with_deadlines(deadline_text: str) -> None:
    _generate_plan()
    if not deadline_text.strip():
        return

    deadlines = _parse_deadline_input(
        raw_text=deadline_text,
        default_title=_selected_goal_title(),
    )
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_post(
        f"{backend_url}/calendar/import-deadlines{_plan_query_suffix()}",
        {"deadlines": deadlines},
        token=st.session_state.get("auth_token"),
    )
    st.session_state["plan_data"] = payload.get("updated_plan")
    st.session_state["deadline_preview"] = payload.get("deadlines", [])
    st.session_state["message"] = (
        "Plan generated with deadline-aware scheduling."
    )


def _daily_review(selected_day: int, completed_today: list[str]) -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_post(
        f"{backend_url}/daily-review{_plan_query_suffix()}",
        {"day": selected_day, "completed_tasks": completed_today},
        token=st.session_state.get("auth_token"),
    )

    st.session_state["plan_data"] = payload.get("updated_plan")
    st.session_state["recommendation"] = payload.get("recommendation")
    st.session_state["difficulty_level"] = payload.get("difficulty_level")
    st.session_state["message"] = payload.get("message")

    # Refresh completed tasks from source of truth.
    try:
        _load_latest_plan()
    except requests.RequestException:
        pass


def _parse_deadline_input(raw_text: str, default_title: str) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    for line in raw_text.splitlines():
        cleaned = line.strip()
        if not cleaned:
            continue
        try:
            parsed_date = datetime.strptime(cleaned, "%d-%m-%Y")
        except ValueError as exc:
            raise ValueError("Each deadline must be in DD-MM-YYYY format.") from exc

        parsed.append(
            {
                "title": default_title,
                "date": parsed_date.strftime("%Y-%m-%d"),
            }
        )
    return parsed


def _import_deadlines(raw_text: str) -> None:
    deadlines = _parse_deadline_input(
        raw_text=raw_text,
        default_title=_selected_goal_title(),
    )
    if not deadlines:
        st.warning("Please add at least one deadline line.")
        return
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_post(
        f"{backend_url}/calendar/import-deadlines{_plan_query_suffix()}",
        {"deadlines": deadlines},
        token=st.session_state.get("auth_token"),
    )
    st.session_state["plan_data"] = payload.get("updated_plan")
    st.session_state["deadline_preview"] = payload.get("deadlines", [])
    st.session_state["message"] = payload.get("message")


def _load_analytics() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_get(
        f"{backend_url}/analytics{_plan_query_suffix()}",
        token=st.session_state.get("auth_token"),
    )
    st.session_state["analytics_data"] = payload


def _load_task_insights() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_get(
        f"{backend_url}/task-insights{_plan_query_suffix()}",
        token=st.session_state.get("auth_token"),
    )
    st.session_state["task_insights_data"] = payload


def _load_profile() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_get(
        f"{backend_url}/auth/profile",
        token=st.session_state.get("auth_token"),
    )
    st.session_state["profile_data"] = payload
    st.session_state["auth_full_name"] = payload.get("full_name") or ""
    st.session_state["auth_whatsapp_number"] = payload.get("whatsapp_number") or ""


def _update_profile() -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = _api_patch(
        f"{backend_url}/auth/profile",
        {
            "full_name": st.session_state.get("auth_full_name", "").strip() or None,
            "whatsapp_number": st.session_state.get("auth_whatsapp_number", "").strip() or None,
        },
        token=st.session_state.get("auth_token"),
    )
    st.session_state["profile_data"] = payload


def _send_reminders(channels: list[str], reminder_day: int | None, custom_message: str) -> None:
    backend_url = st.session_state["backend_url"].rstrip("/")
    payload = {
        "channels": channels,
        "day": reminder_day,
        "custom_message": custom_message.strip() or None,
    }
    response = _api_post(
        f"{backend_url}/reminders/send{_plan_query_suffix()}",
        payload,
        token=st.session_state.get("auth_token"),
    )
    st.session_state["reminder_result"] = response


def _render_auth_top_right() -> None:
    top_left, top_right = st.columns([7, 3])
    with top_left:
        st.title("AI Study Planner")
        st.caption("Minimal frontend connected to your FastAPI backend.")

    with top_right:
        with st.popover("🔐 Account", use_container_width=True):
            st.text_input("Email", key="auth_email")
            st.text_input("Password", key="auth_password", type="password")
            st.text_input("Full Name (optional)", key="auth_full_name")
            st.text_input(
                "WhatsApp Number (optional, +91...)",
                key="auth_whatsapp_number",
                help="Used for WhatsApp reminders.",
            )

            col1, col2 = st.columns(2)
            with col1:
                if st.button("Signup", use_container_width=True):
                    try:
                        backend_url = st.session_state["backend_url"].rstrip("/")
                        _api_post(
                            f"{backend_url}/auth/signup",
                            {
                                "email": st.session_state["auth_email"].strip(),
                                "password": st.session_state["auth_password"],
                                "full_name": st.session_state["auth_full_name"].strip() or None,
                                "whatsapp_number": st.session_state["auth_whatsapp_number"].strip() or None,
                            },
                        )
                        st.success("Signup successful. Please login.")
                    except requests.RequestException as exc:
                        st.error(f"Signup failed: {_format_request_error(exc)}")
            with col2:
                if st.button("Login", use_container_width=True):
                    try:
                        backend_url = st.session_state["backend_url"].rstrip("/")
                        result = _api_post(
                            f"{backend_url}/auth/login",
                            {
                                "email": st.session_state["auth_email"].strip(),
                                "password": st.session_state["auth_password"],
                            },
                        )
                        st.session_state["auth_token"] = result.get("access_token")
                        try:
                            _load_profile()
                        except requests.RequestException:
                            pass
                        st.success("Logged in successfully.")
                    except requests.RequestException as exc:
                        st.error(f"Login failed: {_format_request_error(exc)}")

            if st.session_state.get("auth_token"):
                st.caption("Authenticated")
                profile = st.session_state.get("profile_data") or {}
                if profile.get("whatsapp_number"):
                    st.caption(f"WhatsApp: {profile.get('whatsapp_number')}")
                if st.button("Update Profile", use_container_width=True):
                    try:
                        _update_profile()
                        st.success("Profile updated.")
                    except requests.RequestException as exc:
                        st.error(f"Profile update failed: {_format_request_error(exc)}")
                if st.button("Reload Profile", use_container_width=True):
                    try:
                        _load_profile()
                        st.success("Profile loaded.")
                    except requests.RequestException as exc:
                        st.error(f"Profile fetch failed: {_format_request_error(exc)}")
                if st.button("Logout", use_container_width=True):
                    st.session_state["auth_token"] = None
                    st.session_state["plan_data"] = None
                    st.session_state["completed_tasks"] = []
                    st.session_state["recommendation"] = None
                    st.session_state["difficulty_level"] = None
                    st.session_state["message"] = "Logged out."
                    st.session_state["goals_list"] = []
                    st.session_state["selected_plan_id"] = None
                    st.session_state["profile_data"] = None
            else:
                st.caption("Not authenticated")


def main() -> None:
    st.set_page_config(page_title="AI Study Planner", page_icon=":books:", layout="centered")
    _init_state()

    _render_auth_top_right()

    with st.sidebar:
        st.text_input("Backend URL", key="backend_url")
        if st.button("Load My Goals", use_container_width=True):
            try:
                _load_goals()
                st.success("Goals loaded.")
            except requests.RequestException as exc:
                st.error(f"Could not fetch goals: {_format_request_error(exc)}")

        goals = st.session_state.get("goals_list", [])
        if goals:
            options = [None] + [goal.get("plan_id") for goal in goals]
            labels = {None: "Latest Plan"}
            for goal in goals:
                labels[goal.get("plan_id")] = (
                    f"#{goal.get('plan_id')} - {goal.get('goal', '')[:40]}"
                )
            selected = st.selectbox(
                "Saved Goals",
                options=options,
                format_func=lambda value: labels.get(value, str(value)),
            )
            st.session_state["selected_plan_id"] = selected
            if st.button("Open Selected Goal", use_container_width=True):
                try:
                    _load_latest_plan()
                    st.success("Selected goal loaded.")
                except requests.RequestException as exc:
                    st.error(f"Could not load selected goal: {_format_request_error(exc)}")

        if st.button("Refresh Plan From Server", use_container_width=True):
            try:
                _load_latest_plan()
                st.success("Plan refreshed.")
            except requests.RequestException as exc:
                st.error(f"Could not fetch plan: {_format_request_error(exc)}")

    if not st.session_state.get("auth_token"):
        st.warning("Please login first to use planner endpoints.")
        return

    selected_plan_id = st.session_state.get("selected_plan_id")
    if selected_plan_id is None:
        st.subheader("Goal")
        st.text_area(
            "Enter your study goal",
            key="goal_input",
            height=100,
            placeholder="I have OS, DBMS, DSA exam in 20 days",
        )
        deadline_inline_text = st.text_area(
            "Exam deadlines (optional, one per line: DD-MM-YYYY)",
            key="deadline_inline_text",
            height=80,
            placeholder="10-05-2026\n14-05-2026",
        )
        if st.button("Generate Plan", type="primary"):
            try:
                _generate_plan_with_deadlines(deadline_inline_text)
            except requests.RequestException as exc:
                st.error(f"Plan generation failed: {_format_request_error(exc)}")
            except ValueError as exc:
                st.error(str(exc))
    else:
        st.info(
            f"Viewing saved plan #{selected_plan_id}. Goal input and plan generation are hidden."
        )

    if st.session_state.get("message"):
        st.success(st.session_state["message"])

    if st.session_state.get("recommendation"):
        st.info(f"Recommended next task: {st.session_state['recommendation']}")

    if st.session_state.get("difficulty_level") is not None:
        st.caption(f"Current difficulty level: {st.session_state['difficulty_level']}/5")

    st.divider()
    _render_plan(st.session_state.get("plan_data"))

    st.divider()
    st.subheader("Update Deadlines (Existing Plan)")
    st.caption(f"Default deadline title: {_selected_goal_title()}")
    deadline_text = st.text_area(
        "Add deadlines (one per line: DD-MM-YYYY)",
        key="deadline_input_text",
        height=100,
        placeholder="10-05-2026\n14-05-2026",
    )
    col_deadline1, col_deadline2 = st.columns(2)
    with col_deadline1:
        if st.button("Import Deadlines", use_container_width=True):
            try:
                _import_deadlines(deadline_text)
                st.success("Deadlines imported and plan adjusted.")
            except ValueError as exc:
                st.error(str(exc))
            except requests.RequestException as exc:
                st.error(f"Deadline import failed: {_format_request_error(exc)}")
    with col_deadline2:
        if st.button("Refresh Analytics", use_container_width=True):
            try:
                _load_analytics()
                st.success("Analytics refreshed.")
            except requests.RequestException as exc:
                st.error(f"Analytics fetch failed: {_format_request_error(exc)}")

    deadline_preview = st.session_state.get("deadline_preview", [])
    if deadline_preview:
        st.caption("Imported Deadlines")
        st.table(deadline_preview)

    st.divider()
    st.subheader("Progress Analytics")
    analytics = st.session_state.get("analytics_data")
    if analytics:
        m1, m2, m3 = st.columns(3)
        m1.metric("Completion %", f"{analytics.get('completion_percent', 0)}%")
        m2.metric("Streak (days)", analytics.get("streak_days", 0))
        m3.metric(
            "Risk",
            f"{analytics.get('risk_label', 'low').upper()} ({analytics.get('risk_score', 0)})",
        )
        weak_subjects = analytics.get("weak_subjects", [])
        if weak_subjects:
            st.write(f"Weak subjects: {', '.join(weak_subjects)}")
        st.caption("Missed task trend")
        trend = analytics.get("missed_task_trend", [])
        if trend:
            st.line_chart(
                {
                    "day": [item.get("day", 0) for item in trend],
                    "missed_tasks": [item.get("missed_tasks", 0) for item in trend],
                },
                x="day",
                y="missed_tasks",
            )
        subject_stats = analytics.get("subject_stats", [])
        if subject_stats:
            st.caption("Subject-wise stats")
            st.table(subject_stats)
        recovery_plan = analytics.get("recovery_plan", [])
        if recovery_plan:
            st.caption("Suggested recovery plan")
            for item in recovery_plan:
                st.markdown(f"- {item}")
    else:
        st.info("No analytics yet. Click 'Refresh Analytics' after loading a plan.")

    st.divider()
    st.subheader("Task Priority & Time Estimates")
    if st.button("Load Task Insights", use_container_width=True):
        try:
            _load_task_insights()
            st.success("Task insights loaded.")
        except requests.RequestException as exc:
            st.error(f"Task insights failed: {_format_request_error(exc)}")

    insights_data = st.session_state.get("task_insights_data")
    if insights_data:
        for day_item in insights_data.get("insights", []):
            with st.expander(f"Day {day_item.get('day')}", expanded=False):
                for task_item in day_item.get("tasks", []):
                    st.markdown(
                        f"- {task_item.get('task')}  \n"
                        f"  Priority: **{task_item.get('priority', 'medium')}** | "
                        f"Est. time: **{task_item.get('estimated_minutes', 0)} min** | "
                        f"Focus: **{task_item.get('focus_score', 0)}**"
                    )

    st.divider()
    st.subheader("Reminders")
    reminder_channels = st.multiselect(
        "Select channels",
        options=["email", "telegram", "whatsapp"],
        default=["email"],
    )
    reminder_day = st.number_input(
        "Reminder day (optional, 0 = auto)",
        min_value=0,
        value=0,
        step=1,
    )
    custom_message = st.text_area(
        "Custom reminder message (optional)",
        height=80,
        placeholder="Leave empty to use auto-generated reminder.",
    )
    if st.button("Send Reminder", use_container_width=True):
        try:
            _send_reminders(
                channels=reminder_channels,
                reminder_day=(None if reminder_day == 0 else int(reminder_day)),
                custom_message=custom_message,
            )
            st.success("Reminder request processed.")
        except requests.RequestException as exc:
            st.error(f"Reminder failed: {_format_request_error(exc)}")

    reminder_result = st.session_state.get("reminder_result")
    if reminder_result:
        st.caption(reminder_result.get("message", ""))
        st.text_area(
            "Reminder text sent",
            value=reminder_result.get("reminder_text", ""),
            height=120,
            disabled=True,
        )
        sent = reminder_result.get("sent", [])
        if sent:
            st.table(sent)

    st.divider()
    st.subheader("Daily Update")
    plan_data = st.session_state.get("plan_data")
    if not plan_data:
        st.info("Generate or load a plan to submit daily updates.")
        return

    day_map = {
        int(item.get("day")): item.get("tasks", []) for item in plan_data.get("plan", []) if item.get("day")
    }
    if not day_map:
        st.info("No day entries available.")
        return

    selected_day = st.selectbox("Select day", options=sorted(day_map.keys()))
    tasks_for_day = day_map.get(selected_day, [])
    completed_today = st.multiselect(
        "Mark completed tasks",
        options=tasks_for_day,
        default=[],
    )

    if st.button("Submit Daily Review"):
        try:
            _daily_review(selected_day=selected_day, completed_today=completed_today)
            st.success("Daily review submitted and plan updated.")
        except requests.RequestException as exc:
            st.error(f"Daily review failed: {_format_request_error(exc)}")


if __name__ == "__main__":
    main()
