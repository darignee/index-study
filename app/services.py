"""Study statistics shared by the dashboard, focus mode and analytics sections."""

from collections import defaultdict
from datetime import date, datetime, timedelta

from .academics import TASK_KIND_NAMES
from .extensions import db
from .models import (
    ClassSchedule,
    Course,
    CourseResource,
    Flashcard,
    Note,
    Quiz,
    StudySession,
    Task,
)

DAILY_GOAL_MINUTES = 60
QUALIFYING_DAYS = 3
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def format_minutes(minutes: int) -> str:
    hours, rest = divmod(max(int(minutes), 0), 60)
    if hours and rest:
        return f"{hours}h {rest}m"
    if hours:
        return f"{hours}h"
    return f"{rest}m"


def format_until(minutes: int) -> str:
    """Compact countdown for the next class: 45m, 3h 20m, or 2d 6h."""
    minutes = max(int(minutes), 0)
    if minutes < 60:
        return f"{minutes}m"
    if minutes < 1440:
        hours, rest = divmod(minutes, 60)
        return f"{hours}h {rest}m" if rest else f"{hours}h"
    days, rest = divmod(minutes, 1440)
    hours = rest // 60
    return f"{days}d {hours}h" if hours else f"{days}d"


def minutes_by_day(user_id: int, start: date, end: date) -> dict[date, int]:
    """Total completed study minutes for each day in [start, end]."""
    sessions = (
        StudySession.query.filter(
            StudySession.user_id == user_id,
            StudySession.completed_at >= datetime.combine(start, datetime.min.time()),
            StudySession.completed_at < datetime.combine(end + timedelta(days=1), datetime.min.time()),
        )
        .all()
    )
    totals: dict[date, int] = defaultdict(int)
    for session in sessions:
        totals[session.completed_at.date()] += session.duration_minutes
    return totals


def today_minutes(user_id: int) -> int:
    today = date.today()
    return minutes_by_day(user_id, today, today).get(today, 0)


def qualifying_dates(user_id: int) -> set[date]:
    """Every date on which the student completed at least one hour."""
    totals = minutes_by_day(user_id, date(2000, 1, 1), date.today())
    return {day for day, minutes in totals.items() if minutes >= DAILY_GOAL_MINUTES}


def current_streak(user_id: int) -> int:
    """Count consecutive qualifying days up to today.

    Algorithm: linear backwards scan. Input: the set of qualifying dates.
    Process: start at today (or yesterday, if today is not finished yet) and
    keep stepping back one day while the date is in the set.
    Complexity: O(d) membership tests for d counted days, O(1) each because the
    qualifying dates are stored in a set rather than a list.
    """
    days = qualifying_dates(user_id)
    today = date.today()
    cursor = today if today in days else today - timedelta(days=1)
    if cursor not in days:
        return 0
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def longest_streak(user_id: int) -> int:
    """Find the longest run of consecutive qualifying days.

    Algorithm: sort, then one neighbour scan.
    Complexity: O(d log d) to sort the dates plus O(d) for the scan.
    """
    days = sorted(qualifying_dates(user_id))
    if not days:
        return 0
    best = run = 1
    for previous, current in zip(days, days[1:]):
        run = run + 1 if current - previous == timedelta(days=1) else 1
        best = max(best, run)
    return best


def study_overview(user_id: int) -> dict:
    today = today_minutes(user_id)
    return {
        "today_minutes": today,
        "today_label": format_minutes(today),
        "goal_minutes": DAILY_GOAL_MINUTES,
        "goal_reached": today >= DAILY_GOAL_MINUTES,
        "goal_percent": min(100, round(today / DAILY_GOAL_MINUTES * 100)),
        "current_streak": current_streak(user_id),
        "longest_streak": longest_streak(user_id),
        "qualifies": current_streak(user_id) >= QUALIFYING_DAYS,
    }


def week_start_for(value: date | None = None) -> date:
    value = value or date.today()
    return value - timedelta(days=value.weekday())


def weekly_analytics(user_id: int, week_start: date) -> dict:
    week_end = week_start + timedelta(days=6)
    totals = minutes_by_day(user_id, week_start, week_end)
    days = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        minutes = totals.get(day, 0)
        days.append(
            {
                "date": day,
                "name": DAY_NAMES[offset],
                "short": DAY_NAMES[offset][:3],
                "minutes": minutes,
                "label": format_minutes(minutes),
            }
        )

    total_minutes = sum(d["minutes"] for d in days)
    best = max(days, key=lambda d: (d["minutes"], -days.index(d)))
    studied_days = sum(1 for d in days if d["minutes"] > 0)
    qualifying = sum(1 for d in days if d["minutes"] >= DAILY_GOAL_MINUTES)

    sessions = StudySession.query.filter(
        StudySession.user_id == user_id,
        StudySession.completed_at >= datetime.combine(week_start, datetime.min.time()),
        StudySession.completed_at < datetime.combine(week_end + timedelta(days=1), datetime.min.time()),
    ).count()

    return {
        "week_start": week_start,
        "week_end": week_end,
        "days": days,
        "total_minutes": total_minutes,
        "total_label": format_minutes(total_minutes),
        "average_minutes": round(total_minutes / 7),
        "average_label": format_minutes(round(total_minutes / 7)),
        "best_day": best["name"] if best["minutes"] else None,
        "best_minutes": best["minutes"],
        "best_label": format_minutes(best["minutes"]),
        "studied_days": studied_days,
        "qualifying_days": qualifying,
        "consistency_percent": round(studied_days / 7 * 100),
        "sessions": sessions,
    }


def upcoming_classes(user_id: int, limit: int = 5) -> list[dict]:
    """Next occurrences of each active scheduled class, sorted by start time."""
    now = datetime.now()
    entries = (
        ClassSchedule.query.join(Course)
        .filter(
            ClassSchedule.user_id == user_id,
            ClassSchedule.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .all()
    )
    upcoming = []
    for entry in entries:
        days_ahead = (entry.day_of_week - now.weekday()) % 7
        start = datetime.combine(
            now.date() + timedelta(days=days_ahead), entry.start_time
        )
        if start <= now:
            start += timedelta(days=7)
        upcoming.append(
            {
                "entry": entry,
                "starts_at": start,
                "minutes_until": int((start - now).total_seconds() // 60),
            }
        )
    upcoming.sort(key=lambda item: item["starts_at"])
    return upcoming[:limit]


def active_courses(user_id: int):
    return Course.query.filter_by(user_id=user_id, deleted_at=None).order_by(
        Course.code
    )


# ---------- Recently Deleted ----------

TRASH_KIND_LABELS = {
    "task": "Task",
    "course": "Course",
    "meeting": "Class meeting",
    "card": "Flashcard",
    "quiz": "Quiz",
    "resource": "Resource",
    "note": "Note",
}

TRASH_ICONS = {
    "task": "bi-check2-square",
    "course": "bi-journal-bookmark",
    "meeting": "bi-calendar3",
    "card": "bi-layers",
    "quiz": "bi-ui-checks",
    "resource": "bi-folder2-open",
    "note": "bi-journal-text",
}


def _truncate(value: str, limit: int = 120) -> str:
    value = " ".join((value or "").split())
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def trash_items(user_id: int) -> list[dict]:
    """Every soft-deleted record still visible in the student's trash.

    Items belonging to a deleted course stay attached to that course and are
    not listed separately; restoring the course brings them back with it.
    """
    items: list[dict] = []

    def add(kind: str, item, title: str, detail: str = "", course: str = "") -> None:
        items.append(
            {
                "kind": kind,
                "id": item.id,
                "kind_label": TRASH_KIND_LABELS[kind],
                "icon": TRASH_ICONS[kind],
                "title": title,
                "detail": detail,
                "course": course,
                "deleted_at": item.deleted_at,
            }
        )

    for task in (
        Task.query.filter_by(user_id=user_id)
        .filter(Task.deleted_at.isnot(None))
        .all()
    ):
        course = task.course.code if task.course else ""
        detail = f"{task.priority.title()} priority"
        if task.kind != "task":
            detail = f"{TASK_KIND_NAMES.get(task.kind, 'Requirement')} · {detail}"
        if task.description:
            detail += f" · {_truncate(task.description, 90)}"
        add("task", task, task.title, detail, course)

    for course in (
        Course.query.filter_by(user_id=user_id)
        .filter(Course.deleted_at.isnot(None))
        .all()
    ):
        meetings = ClassSchedule.query.filter_by(
            course_id=course.id, deleted_at=None
        ).count()
        resources = CourseResource.query.filter_by(
            course_id=course.id, deleted_at=None
        ).count()
        detail = f"{course.name} · {meetings} meeting(s) · {resources} resource(s)"
        add("course", course, course.code, detail)

    for entry in (
        ClassSchedule.query.join(Course)
        .filter(
            ClassSchedule.user_id == user_id,
            ClassSchedule.deleted_at.isnot(None),
            Course.deleted_at.is_(None),
        )
        .all()
    ):
        detail = (
            f"{DAY_NAMES[entry.day_of_week]} "
            f"{entry.start_time.strftime('%H:%M')}–{entry.end_time.strftime('%H:%M')}"
        )
        extra = " · ".join(part for part in [entry.room, entry.instructor] if part)
        if extra:
            detail += f" · {extra}"
        add("meeting", entry, f"{entry.course.code} · {entry.course.name}", detail)

    for card in (
        Flashcard.query.join(Course)
        .filter(
            Flashcard.deleted_at.isnot(None),
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
        )
        .all()
    ):
        add(
            "card",
            card,
            _truncate(card.front, 90),
            _truncate(card.back, 110),
            card.course.code,
        )

    for quiz in (
        Quiz.query.join(Course)
        .filter(
            Quiz.deleted_at.isnot(None),
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
        )
        .all()
    ):
        add(
            "quiz",
            quiz,
            quiz.title,
            f"{len(quiz.questions)} question(s) · includes saved results",
            quiz.course.code,
        )

    for resource in (
        CourseResource.query.join(Course)
        .filter(
            CourseResource.deleted_at.isnot(None),
            Course.user_id == user_id,
            Course.deleted_at.is_(None),
        )
        .all()
    ):
        kind = "file" if resource.kind == "file" else "link"
        add(
            "resource",
            resource,
            resource.title,
            f"{kind.title()} resource",
            resource.course.code,
        )

    for note in (
        Note.query.filter_by(user_id=user_id)
        .filter(Note.deleted_at.isnot(None))
        .all()
    ):
        detail = "Personal note"
        if note.folder:
            detail = f"Folder: {note.folder}"
        add(
            "note",
            note,
            note.title,
            detail,
            note.course.code if note.course else "",
        )

    items.sort(key=lambda item: (item["deleted_at"] or datetime.min), reverse=True)
    return items


def trash_count(user_id: int) -> int:
    return len(trash_items(user_id))


def active_tasks(user_id: int):
    return Task.query.filter(
        Task.user_id == user_id,
        Task.deleted_at.is_(None),
        Task.completed.is_(False),
    )


PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def task_sort_key(task: Task):
    """Priority first, then nearest deadline, then course, then newest.

    Returns a tuple, which is the data structure that lets Python compare all
    four keys in order. Sorting the resulting list is O(n log n).
    """
    deadline = task.deadline or datetime.max
    course_code = task.course.code.lower() if task.course else "~"
    return (PRIORITY_RANK.get(task.priority, 3), deadline, course_code, -task.id)


def sort_tasks(tasks) -> list[Task]:
    """Return the tasks in display order.

    Algorithm: multi-key comparison sort (Python's Timsort).
    Input: an unordered list of Task rows. Process: compare the tuple keys.
    Output: a new list ordered by priority, deadline, course and id.
    Complexity: O(n log n) time, O(n) extra space for the new list.
    """
    return sorted(tasks, key=task_sort_key)


def pending_task_count(user_id: int) -> int:
    return active_tasks(user_id).count()
