from calendar import monthrange
from datetime import date, datetime, time, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..academics import (
    ASSESSMENT_CATEGORY_NAMES,
    EVENT_CATEGORIES,
    EVENT_CATEGORY_IDS,
    EVENT_CATEGORY_MAP,
)
from ..extensions import db
from ..models import Assessment, CalendarEvent, ClassSchedule, Course, Task

calendar_bp = Blueprint("calendar", __name__, url_prefix="/calendar")

VIEWS = {"month", "week", "day"}
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _anchor():
    raw = request.args.get("date", "")
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return date.today()


def owned_event(event_id: int) -> CalendarEvent:
    event = db.session.get(CalendarEvent, event_id)
    if event is None or event.user_id != current_user.id:
        abort(404)
    return event


def parse_time(value: str):
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def _range_for(view: str, anchor: date):
    if view == "month":
        first = anchor.replace(day=1)
        grid_start = first - timedelta(days=first.weekday())
        last = anchor.replace(day=monthrange(anchor.year, anchor.month)[1])
        grid_end = last + timedelta(days=6 - last.weekday())
        return grid_start, grid_end
    if view == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return start, start + timedelta(days=6)
    return anchor, anchor


def _step(view: str, anchor: date, direction: int):
    if view == "month":
        month = anchor.month + direction
        year = anchor.year
        if month < 1:
            month = 12
            year -= 1
        elif month > 12:
            month = 1
            year += 1
        day = min(anchor.day, monthrange(year, month)[1])
        return date(year, month, day)
    if view == "week":
        return anchor + timedelta(days=7 * direction)
    return anchor + timedelta(days=direction)


def _event(
    *,
    title,
    category,
    start,
    end=None,
    subtitle="",
    url="",
    editable=False,
    event_id=None,
    kind="event",
    reminder_minutes=0,
    description="",
    completed=False,
    course_id=None,
    all_day=False,
):
    meta = EVENT_CATEGORY_MAP.get(category, EVENT_CATEGORY_MAP["other"])
    return {
        "id": event_id,
        "kind": kind,
        "title": title,
        "subtitle": subtitle,
        "category": category,
        "category_name": meta["name"],
        "class": meta["class"],
        "start": start,
        "end": end,
        "date": start.date(),
        "time_label": "All day"
        if start.time() == time.min and end is None
        else start.strftime("%H:%M")
        + (f"–{end.strftime('%H:%M')}" if end else ""),
        "url": url,
        "editable": editable,
        "reminder_minutes": reminder_minutes,
        "description": description,
        "completed": completed,
        "course_id": course_id,
        "all_day": all_day,
    }


def _events_between(user_id: int, start_date: date, end_date: date):
    range_start = datetime.combine(start_date, time.min)
    range_end = datetime.combine(end_date + timedelta(days=1), time.min)
    events = []

    assessments = (
        Assessment.query.filter_by(user_id=user_id, deleted_at=None)
        .filter(Assessment.due_at.isnot(None))
        .filter(Assessment.due_at >= range_start, Assessment.due_at < range_end)
        .all()
    )
    linked_task_ids = {item.task_id for item in assessments if item.task_id}
    for assessment in assessments:
        events.append(
            _event(
                title=assessment.title,
                category=assessment.category
                if assessment.category in EVENT_CATEGORY_IDS
                else "other",
                start=assessment.due_at,
                subtitle=" · ".join(
                    part
                    for part in [
                        assessment.course.code if assessment.course else "",
                        ASSESSMENT_CATEGORY_NAMES.get(assessment.category, ""),
                        "Completed" if assessment.status == "completed" else "",
                    ]
                    if part
                ),
                url=url_for("assignments.index"),
                kind="assessment",
                completed=assessment.status == "completed",
            )
        )

    tasks = (
        Task.query.filter_by(user_id=user_id, deleted_at=None)
        .filter(Task.deadline.isnot(None))
        .filter(Task.deadline >= range_start, Task.deadline < range_end)
        .all()
    )
    for task in tasks:
        if task.id in linked_task_ids:
            continue
        events.append(
            _event(
                title=task.title,
                category="task",
                start=task.deadline,
                subtitle=" · ".join(
                    part
                    for part in [
                        task.course.code if task.course and not task.course.deleted_at else "",
                        "High priority" if task.priority == "high" else "",
                    ]
                    if part
                ),
                url=url_for("tasks.index"),
                kind="task",
                completed=task.completed,
            )
        )

    entries = (
        ClassSchedule.query.join(Course)
        .filter(
            ClassSchedule.user_id == user_id,
            ClassSchedule.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .all()
    )
    cursor = start_date
    while cursor <= end_date:
        weekday = cursor.weekday()
        for entry in entries:
            if entry.day_of_week != weekday:
                continue
            begin = datetime.combine(cursor, entry.start_time)
            finish = datetime.combine(cursor, entry.end_time)
            events.append(
                _event(
                    title=f"{entry.course.code} · {entry.course.name}",
                    category="class",
                    start=begin,
                    end=finish,
                    subtitle=" · ".join(
                        part for part in [entry.room, entry.instructor] if part
                    ),
                    url=url_for("schedule.index"),
                    kind="class",
                )
            )
        cursor += timedelta(days=1)

    personal = (
        CalendarEvent.query.filter_by(user_id=user_id)
        .filter(CalendarEvent.start_at >= range_start, CalendarEvent.start_at < range_end)
        .all()
    )
    for item in personal:
        end = item.end_at
        if item.all_day:
            begin = datetime.combine(item.start_at.date(), time.min)
            end = None
        else:
            begin = item.start_at
        events.append(
            _event(
                title=item.title,
                category=item.category,
                start=begin,
                end=end,
                subtitle=" · ".join(
                    part
                    for part in [
                        item.course.code if item.course else "",
                        item.description or "",
                    ]
                    if part
                ),
                url=url_for("calendar.index", view="day", date=begin.date().isoformat()),
                kind="personal",
                editable=True,
                event_id=item.id,
                reminder_minutes=item.reminder_minutes,
                description=item.description or "",
                course_id=item.course_id,
                all_day=item.all_day,
            )
        )

    events.sort(key=lambda item: (item["start"], item["title"].lower()))
    return events


@calendar_bp.route("/")
@login_required
def index():
    view = request.args.get("view", "month")
    if view not in VIEWS:
        view = "month"
    anchor = _anchor()
    start, end = _range_for(view, anchor)
    events = _events_between(current_user.id, start, end)

    by_date = {}
    for event in events:
        by_date.setdefault(event["date"], []).append(event)

    days = []
    cursor = start
    while cursor <= end:
        days.append({"date": cursor, "events": by_date.get(cursor, [])})
        cursor += timedelta(days=1)

    weeks = [days[index:index + 7] for index in range(0, len(days), 7)] if view == "month" else []

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    today = date.today()
    title_label = (
        anchor.strftime("%B %Y")
        if view == "month"
        else f"{start.strftime('%b %d')} – {end.strftime('%b %d, %Y')}"
        if view == "week"
        else anchor.strftime("%A, %B %d, %Y")
    )

    upcoming_reminders = [
        event
        for event in events
        if event["start"] >= datetime.now()
        and (event["reminder_minutes"] or event["editable"])
    ][:40]

    return render_template(
        "sections/calendar.html",
        view=view,
        anchor=anchor,
        today=today,
        start=start,
        end=end,
        days=days,
        weeks=weeks,
        events=events,
        title_label=title_label,
        prev_date=_step(view, anchor, -1).isoformat(),
        next_date=_step(view, anchor, 1).isoformat(),
        today_date=today.isoformat(),
        courses=courses,
        event_categories=EVENT_CATEGORIES,
        day_names=DAY_NAMES,
        upcoming_reminders=upcoming_reminders,
    )


def _apply_event(event: CalendarEvent, form) -> str | None:
    title = form.get("title", "").strip()
    if not title:
        return "Give the event a title."
    if len(title) > 200:
        return "That title is too long (200 characters max)."

    category = form.get("category", "personal")
    if category not in EVENT_CATEGORY_IDS:
        category = "personal"

    raw_date = form.get("start_date", "")
    try:
        event_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError:
        return "Choose a valid event date."

    all_day = form.get("all_day") == "on"
    if all_day:
        start_at = datetime.combine(event_date, time.min)
        end_at = None
    else:
        start_time = parse_time(form.get("start_time", ""))
        if start_time is None:
            return "Choose a valid start time."
        start_at = datetime.combine(event_date, start_time)
        end_time = parse_time(form.get("end_time", ""))
        end_at = datetime.combine(event_date, end_time) if end_time else None
        if end_at is not None and end_at <= start_at:
            return "The end time must be after the start time."

    course = None
    course_id = form.get("course_id", type=int)
    if course_id:
        course = db.session.get(Course, course_id)
        if (
            course is None
            or course.user_id != current_user.id
            or course.deleted_at is not None
        ):
            return "That course is not available."

    try:
        reminder = max(0, min(10080, int(form.get("reminder_minutes", 0))))
    except (TypeError, ValueError):
        reminder = 0

    event.title = title
    event.description = form.get("description", "").strip()[:5000] or None
    event.category = category
    event.start_at = start_at
    event.end_at = end_at
    event.all_day = all_day
    event.reminder_minutes = reminder
    event.course_id = course.id if course else None
    return None


@calendar_bp.route("/new", methods=["POST"])
@login_required
def create():
    event = CalendarEvent(user_id=current_user.id)
    error = _apply_event(event, request.form)
    if error:
        flash(error, "danger")
    else:
        db.session.add(event)
        db.session.commit()
        flash("Event added to your calendar.", "success")

    return redirect(
        request.form.get("next")
        or url_for(
            "calendar.index",
            view=request.form.get("view", "month"),
            date=request.form.get("start_date") or date.today().isoformat(),
        )
    )


@calendar_bp.route("/<int:event_id>/edit", methods=["POST"])
@login_required
def edit(event_id):
    event = owned_event(event_id)
    error = _apply_event(event, request.form)
    if error:
        flash(error, "danger")
    else:
        db.session.commit()
        flash("Event updated.", "success")

    return redirect(
        request.form.get("next")
        or url_for(
            "calendar.index",
            view=request.form.get("view", "month"),
            date=request.form.get("start_date") or event.start_at.date().isoformat(),
        )
    )


@calendar_bp.route("/<int:event_id>/delete", methods=["POST"])
@login_required
def delete(event_id):
    event = owned_event(event_id)
    db.session.delete(event)
    db.session.commit()
    flash("Event deleted.", "info")
    return redirect(
        request.form.get("next")
        or url_for("calendar.index", view="month", date=event.start_at.date())
    )
