"""Academic constants and calculations shared by the new sections.

Everything here is computed from records the student already created; no
official school policy is assumed. Grading weights are fully configurable.
"""

from datetime import datetime, time, timedelta
from types import SimpleNamespace

from .extensions import db
from .models import (
    Assessment,
    FlashcardReview,
    StudyGoal,
    StudySession,
    Task,
)

ASSESSMENT_CATEGORIES = [
    {"id": "assignment", "name": "Assignment", "icon": "bi-journal-text"},
    {"id": "quiz", "name": "Quiz", "icon": "bi-ui-checks"},
    {"id": "exam", "name": "Examination", "icon": "bi-clipboard2-pulse"},
    {"id": "project", "name": "Project", "icon": "bi-kanban"},
    {"id": "research", "name": "Research paper", "icon": "bi-file-earmark-richtext"},
    {"id": "presentation", "name": "Presentation", "icon": "bi-easel2"},
    {"id": "other", "name": "Other requirement", "icon": "bi-collection"},
]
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


def assessment_state(assessment, now=None):
    """Classification used by filters, badges and the calendar."""
    now = now or datetime.now()
    if assessment.status == "completed":
        return "completed"
    if assessment.due_at and assessment.due_at < now:
        return "overdue"
    if assessment.due_at and (assessment.due_at - now) <= timedelta(days=3):
        return "soon"
    return "upcoming"


def assessment_rows(user_id, now=None):
    now = now or datetime.now()
    rows = (
        Assessment.query.filter_by(user_id=user_id, deleted_at=None)
        .order_by(Assessment.due_at.is_(None), Assessment.due_at.asc())
        .all()
    )
    for row in rows:
        row.state = assessment_state(row, now)
        row.countdown = format_countdown(row.due_at, now)
        row.category_name = ASSESSMENT_CATEGORY_NAMES.get(row.category, "Other")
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
            assessment = db.session.get(Assessment, assessment_id)
            if (
                assessment is None
                or assessment.user_id != user_id
                or assessment.deleted_at is not None
            ):
                return 0.0
            done = (
                assessment.status == "completed"
                and assessment.completed_at
                and start <= assessment.completed_at < end
            )
            return 1.0 if done else 0.0
        return float(
            Assessment.query.filter(
                Assessment.user_id == user_id,
                Assessment.deleted_at.is_(None),
                Assessment.status == "completed",
                Assessment.completed_at >= start,
                Assessment.completed_at < end,
            ).count()
        )

    return 0.0


def goal_payload(goal, day=None):
    day = day or goal.goal_date
    value = goal_value(goal.user_id, goal.kind, day, goal.assessment_id)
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


# ---------------------------------------------------------------- grades


def _valid_entry(entry):
    return (
        entry.score is not None
        and entry.total is not None
        and float(entry.total) > 0
    )


def grade_summary(settings):
    """Return a transparent breakdown for weighted or points grading."""
    entries = list(settings.entries)
    valid = [entry for entry in entries if _valid_entry(entry)]
    missing = [entry for entry in entries if not _valid_entry(entry)]

    for entry in valid:
        entry.percent = round(float(entry.score) / float(entry.total) * 100, 2)

    earned = sum(float(entry.score) for entry in valid)
    possible = sum(float(entry.total) for entry in valid)
    points_percent = round(earned / possible * 100, 2) if possible else None

    by_category = {}
    for category in settings.categories:
        by_category[category.id] = {
            "category": category,
            "entries": [],
            "earned": 0.0,
            "possible": 0.0,
            "average": None,
            "weight": float(category.weight or 0),
            "contribution": 0.0,
        }
    uncategorized = {
        "category": None,
        "entries": [],
        "earned": 0.0,
        "possible": 0.0,
        "average": None,
        "weight": 0.0,
        "contribution": 0.0,
    }

    entry_weighted = []
    weighted_points = 0.0
    graded_weight = 0.0
    for entry in valid:
        entry_weight = float(entry.weight or 0)
        if entry_weight > 0:
            contribution = round(entry.percent * entry_weight / 100, 2)
            entry.contribution = contribution
            entry_weighted.append(entry)
            weighted_points += contribution
            graded_weight += entry_weight

    for entry in valid:
        if float(entry.weight or 0) > 0:
            continue
        bucket = by_category.get(entry.category_id, uncategorized)
        bucket["entries"].append(entry)
        bucket["earned"] += float(entry.score)
        bucket["possible"] += float(entry.total)

    buckets = list(by_category.values())
    if uncategorized["entries"]:
        buckets.append(uncategorized)

    for bucket in buckets:
        if bucket["possible"] > 0:
            bucket["average"] = round(bucket["earned"] / bucket["possible"] * 100, 2)
        if bucket["category"] is not None and bucket["average"] is not None:
            graded_weight += bucket["weight"]
            bucket["contribution"] = round(bucket["average"] * bucket["weight"] / 100, 2)
            weighted_points += bucket["contribution"]
        if bucket["category"] is not None:
            bucket["category"].summary = bucket

    weighted_percent = (
        round(weighted_points / graded_weight * 100, 2) if graded_weight > 0 else None
    )
    current = weighted_percent if settings.method == "weighted" else points_percent

    highest = max(valid, key=lambda entry: entry.percent) if valid else None
    lowest = min(valid, key=lambda entry: entry.percent) if valid else None

    return SimpleNamespace(
        method=settings.method,
        method_name="Weighted average" if settings.method == "weighted" else "Points-based average",
        entries=entries,
        valid=valid,
        missing=missing,
        buckets=buckets,
        earned=round(earned, 2),
        possible=round(possible, 2),
        points_percent=points_percent,
        weighted_percent=weighted_percent,
        current=current,
        graded_weight=round(graded_weight, 2),
        highest=highest,
        lowest=lowest,
        entry_weighted=entry_weighted,
        category_weight_total=round(
            sum(float(c.weight or 0) for c in settings.categories), 2
        ),
    )


def target_grade_estimate(settings, summary, target, remaining_weight=None, remaining_points=None):
    """Estimate the average needed on remaining work.

    The assumption is explicit: the current grade represents everything graded
    so far. For weighted grading, ``remaining_weight`` is the percentage of the
    final grade still ungraded. For points grading, ``remaining_points`` is the
    number of points still available.
    """
    result = {
        "possible": False,
        "message": "",
        "needed_percent": None,
        "assumption": "",
    }
    if summary.current is None:
        result["message"] = "Add at least one graded assessment first."
        return result

    if target is None or target < 0 or target > 100:
        result["message"] = "Enter a target between 0 and 100."
        return result

    if settings.method == "weighted":
        remaining = float(remaining_weight or 0)
        if remaining <= 0 or remaining > 100:
            result["message"] = "Enter the remaining weight between 0 and 100%."
            return result
        graded = 100 - remaining
        needed = (target - summary.current * graded / 100) / (remaining / 100)
        result["assumption"] = (
            f"Assumes the current {summary.current:g}% average applies to the "
            f"{graded:g}% already graded, and the remaining {remaining:g}% is "
            "made up of assessments you have not entered yet."
        )
    else:
        remaining = float(remaining_points or 0)
        if remaining <= 0:
            result["message"] = "Enter the number of points still available."
            return result
        final_points = summary.possible + remaining
        needed_points = target / 100 * final_points - summary.earned
        needed = needed_points / remaining * 100
        result["assumption"] = (
            f"Assumes {summary.earned:g} of {summary.possible:g} points are "
            f"recorded and {remaining:g} more points are still available."
        )

    result["possible"] = True
    result["needed_percent"] = round(needed, 2)
    if needed <= 0:
        result["message"] = "You have already secured that target if your current work stands."
    elif needed > 100:
        result["message"] = "That target needs more than 100% on the remaining work."
    else:
        result["message"] = f"You need about {needed:.2f}% on the remaining work."
    return result


def ensure_grade_settings(user_id, course):
    """Return the grade settings for a course, creating an empty record."""
    from .models import GradeSettings

    settings = GradeSettings.query.filter_by(user_id=user_id, course_id=course.id).first()
    if settings is None:
        settings = GradeSettings(user_id=user_id, course_id=course.id)
        db.session.add(settings)
        db.session.flush()
    return settings
