"""Academic constants and calculations shared by the new sections.

Everything here is computed from records the student already created; no
official school policy is assumed.
"""

from datetime import datetime, time, timedelta
from types import SimpleNamespace

from .extensions import db
from .models import FlashcardReview, StudyGoal, StudySession, Task

ASSESSMENT_CATEGORIES = [
    {"id": "assignment", "name": "Assignment", "icon": "bi-journal-text"},
    {"id": "quiz", "name": "Quiz", "icon": "bi-ui-checks"},
    {"id": "exam", "name": "Examination", "icon": "bi-clipboard2-pulse"},
    {"id": "project", "name": "Project", "icon": "bi-kanban"},
    {"id": "research", "name": "Research paper", "icon": "bi-file-earmark-richtext"},
    {"id": "presentation", "name": "Presentation", "icon": "bi-easel2"},
    {"id": "other", "name": "Other requirement", "icon": "bi-collection"},
]
# A plain task is the first kind. The rest are the old assignment/exam
# categories, now stored in the same table and edited on the same page.
TASK_KINDS = [{"id": "task", "name": "Task", "icon": "bi-check2-square"}] + ASSESSMENT_CATEGORIES
TASK_KIND_IDS = {item["id"] for item in TASK_KINDS}
TASK_KIND_NAMES = {item["id"]: item["name"] for item in TASK_KINDS}

ASSESSMENT_CATEGORY_IDS = {item["id"] for item in ASSESSMENT_CATEGORIES}
ASSESSMENT_CATEGORY_NAMES = {item["id"]: item["name"] for item in ASSESSMENT_CATEGORIES}

ASSESSMENT_STATUSES = [
    {"id": "not_started", "name": "Not started"},
    {"id": "in_progress", "name": "In progress"},
    {"id": "completed", "name": "Completed"},
]
ASSESSMENT_STATUS_IDS = {item["id"] for item in ASSESSMENT_STATUSES}
ASSESSMENT_STATUS_NAMES = {item["id"]: item["name"] for item in ASSESSMENT_STATUSES}

GOAL_KINDS = [
    {
        "id": "study_minutes",
        "name": "Study time (minutes)",
        "short": "Study minutes",
        "icon": "bi-clock-history",
        "default": 60,
        "step": 15,
        "unit": "min",
    },
    {
        "id": "tasks",
        "name": "Tasks completed",
        "short": "Tasks",
        "icon": "bi-check2-square",
        "default": 3,
        "step": 1,
        "unit": "tasks",
    },
    {
        "id": "courses",
        "name": "Courses reviewed",
        "short": "Courses",
        "icon": "bi-journal-bookmark",
        "default": 1,
        "step": 1,
        "unit": "courses",
    },
    {
        "id": "flashcards",
        "name": "Flashcards reviewed",
        "short": "Flashcards",
        "icon": "bi-layers",
        "default": 10,
        "step": 5,
        "unit": "cards",
    },
    {
        "id": "assessment",
        "name": "Academic requirement finished",
        "short": "Requirement",
        "icon": "bi-clipboard-check",
        "default": 1,
        "step": 1,
        "unit": "items",
    },
]
GOAL_KIND_IDS = {item["id"] for item in GOAL_KINDS}
GOAL_KIND_MAP = {item["id"]: item for item in GOAL_KINDS}

EVENT_CATEGORIES = [
    {"id": "personal", "name": "Personal", "class": "event-personal"},
    {"id": "study", "name": "Study session", "class": "event-study"},
    {"id": "class", "name": "Class", "class": "event-class"},
    {"id": "task", "name": "Task deadline", "class": "event-task"},
    {"id": "assignment", "name": "Assignment", "class": "event-assignment"},
    {"id": "quiz", "name": "Quiz", "class": "event-quiz"},
    {"id": "exam", "name": "Examination", "class": "event-exam"},
    {"id": "project", "name": "Project", "class": "event-project"},
    {"id": "other", "name": "Other", "class": "event-other"},
]
EVENT_CATEGORY_IDS = {item["id"] for item in EVENT_CATEGORIES}
EVENT_CATEGORY_MAP = {item["id"]: item for item in EVENT_CATEGORIES}


def _day_bounds(day):
    start = datetime.combine(day, time.min)
    return start, start + timedelta(days=1)


def format_countdown(moment, now=None):
    """Human countdown such as 'in 3d 4h' or '2h overdue'."""
    if moment is None:
        return ""
    now = now or datetime.now()
    delta = moment - now
    seconds = int(delta.total_seconds())
    overdue = seconds < 0
    seconds = abs(seconds)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        label = f"{days}d {hours}h"
    elif hours:
        label = f"{hours}h {minutes}m"
    elif minutes:
        label = f"{minutes}m"
    else:
        label = "under a minute"
    return f"{label} overdue" if overdue else f"in {label}"


def assessment_state(task, now=None):
    """Classification used by filters, badges and the calendar."""
    now = now or datetime.now()
    if task.status == "completed" or task.completed:
        return "completed"
    if task.deadline and task.deadline < now:
        return "overdue"
    if task.deadline and (task.deadline - now) <= timedelta(days=3):
        return "soon"
    return "upcoming"


def requirement_rows(user_id, now=None):
    """Assignments and exams, stored as tasks whose kind is not 'task'."""
    now = now or datetime.now()
    rows = (
        Task.query.filter_by(user_id=user_id, deleted_at=None)
        .filter(Task.kind != "task")
        .order_by(Task.deadline.is_(None), Task.deadline.asc())
        .all()
    )
    for row in rows:
        row.state = assessment_state(row, now)
        row.countdown = format_countdown(row.deadline, now)
        row.category_name = ASSESSMENT_CATEGORY_NAMES.get(row.kind, "Other")
        row.status_name = ASSESSMENT_STATUS_NAMES.get(row.status, "Not started")
    return rows


def goal_value(user_id, kind, day, assessment_id=None):
    """Actual recorded progress for one goal on one day."""
    start, end = _day_bounds(day)

    if kind == "study_minutes":
        total = (
            db.session.query(db.func.coalesce(db.func.sum(StudySession.duration_minutes), 0))
            .filter(
                StudySession.user_id == user_id,
                StudySession.completed_at >= start,
                StudySession.completed_at < end,
            )
            .scalar()
        )
        return float(total or 0)

    if kind == "tasks":
        return float(
            Task.query.filter(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.completed.is_(True),
                Task.completed_at >= start,
                Task.completed_at < end,
            ).count()
        )

    if kind == "courses":
        session_courses = {
            row[0]
            for row in db.session.query(StudySession.course_id)
            .filter(
                StudySession.user_id == user_id,
                StudySession.course_id.isnot(None),
                StudySession.completed_at >= start,
                StudySession.completed_at < end,
            )
            .distinct()
            .all()
        }
        task_courses = {
            row[0]
            for row in db.session.query(Task.course_id)
            .filter(
                Task.user_id == user_id,
                Task.course_id.isnot(None),
                Task.deleted_at.is_(None),
                Task.completed.is_(True),
                Task.completed_at >= start,
                Task.completed_at < end,
            )
            .distinct()
            .all()
        }
        return float(len(session_courses | task_courses))

    if kind == "flashcards":
        return float(
            FlashcardReview.query.filter(
                FlashcardReview.user_id == user_id,
                FlashcardReview.reviewed_at >= start,
                FlashcardReview.reviewed_at < end,
            ).count()
        )

    if kind == "assessment":
        if assessment_id:
            task = db.session.get(Task, assessment_id)
            if (
                task is None
                or task.user_id != user_id
                or task.deleted_at is not None
                or task.kind == "task"
            ):
                return 0.0
            done = (
                task.status == "completed"
                and task.completed_at
                and start <= task.completed_at < end
            )
            return 1.0 if done else 0.0
        return float(
            Task.query.filter(
                Task.user_id == user_id,
                Task.deleted_at.is_(None),
                Task.kind != "task",
                Task.status == "completed",
                Task.completed_at >= start,
                Task.completed_at < end,
            ).count()
        )

    return 0.0


def goal_payload(goal, day=None):
    day = day or goal.goal_date
    value = goal_value(goal.user_id, goal.kind, day, goal.task_id)
    target = float(goal.target or 0)
    percent = min(100, round(value / target * 100)) if target > 0 else 0
    meta = GOAL_KIND_MAP.get(goal.kind, GOAL_KIND_MAP["study_minutes"])
    return SimpleNamespace(
        goal=goal,
        kind=goal.kind,
        name=meta["short"],
        icon=meta["icon"],
        unit=meta["unit"],
        value=value,
        target=target,
        remaining=max(0.0, target - value),
        percent=percent,
        complete=target > 0 and value >= target,
        value_label=f"{value:g}",
        target_label=f"{target:g}",
        remaining_label=f"{max(0.0, target - value):g}",
    )


def goals_for_day(user_id, day):
    goals = (
        StudyGoal.query.filter_by(user_id=user_id, goal_date=day)
        .order_by(StudyGoal.created_at)
        .all()
    )
    return [goal_payload(goal, day) for goal in goals]


def goal_summary(user_id, day):
    rows = goals_for_day(user_id, day)
    completed = sum(1 for row in rows if row.complete)
    return SimpleNamespace(
        day=day,
        rows=rows,
        total=len(rows),
        completed=completed,
        percent=round(completed / len(rows) * 100) if rows else 0,
    )


def goal_history(user_id, days=7, end_day=None):
    end_day = end_day or datetime.now().date()
    history = []
    for offset in range(days - 1, -1, -1):
        day = end_day - timedelta(days=offset)
        summary = goal_summary(user_id, day)
        history.append(summary)
    return history
