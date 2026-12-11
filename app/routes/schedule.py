from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import ClassSchedule, Course
from ..services import upcoming_classes

schedule_bp = Blueprint("schedule", __name__, url_prefix="/schedule")

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def parse_time(value: str):
    try:
        return datetime.strptime(value, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def owned_entry(entry_id: int, include_deleted: bool = False) -> ClassSchedule:
    entry = db.session.get(ClassSchedule, entry_id)
    if entry is None or entry.user_id != current_user.id:
        abort(404)
    if entry.deleted_at is not None and not include_deleted:
        abort(404)
    return entry


def overlapping_entry(entry: ClassSchedule, day: int, start, end):
    """Return another active meeting that overlaps the proposed time, if any."""
    query = (
        ClassSchedule.query.join(Course)
        .filter(
            ClassSchedule.user_id == current_user.id,
            ClassSchedule.day_of_week == day,
            ClassSchedule.deleted_at.is_(None),
            Course.deleted_at.is_(None),
            ClassSchedule.start_time < end,
            ClassSchedule.end_time > start,
        )
    )
    if entry.id is not None:
        query = query.filter(ClassSchedule.id != entry.id)
    return query.order_by(ClassSchedule.start_time).first()


def conflict_message(entry: ClassSchedule, day: int, start, end) -> str | None:
    conflict = overlapping_entry(entry, day, start, end)
    if conflict is None:
        return None
    return (
        f"This overlaps with {conflict.course.code} · {conflict.course.name} on "
        f"{DAY_NAMES[day]} from {conflict.start_time.strftime('%H:%M')} to "
        f"{conflict.end_time.strftime('%H:%M')}. Choose a different time."
    )


def apply_form(entry: ClassSchedule, form) -> str | None:
    """Populate an entry from form data. Returns an error message or None."""
    course_id = form.get("course_id", type=int)
    course = db.session.get(Course, course_id) if course_id else None
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        return "Choose one of your active courses."

    try:
        day = int(form.get("day_of_week", -1))
    except (TypeError, ValueError):
        day = -1
    if day not in range(7):
        return "Choose a valid class day."

    start = parse_time(form.get("start_time", ""))
    end = parse_time(form.get("end_time", ""))
    if start is None or end is None:
        return "Enter a valid start and end time."
    if start >= end:
        return "The end time must be after the start time."

    conflict = conflict_message(entry, day, start, end)
    if conflict:
        return conflict

    entry.course_id = course.id
    entry.day_of_week = day
    entry.start_time = start
    entry.end_time = end
    entry.instructor = form.get("instructor", "").strip()[:120] or None
    entry.room = form.get("room", "").strip()[:120] or None
    return None


@schedule_bp.route("/")
@login_required
def index():
    entries = (
        ClassSchedule.query.join(Course)
        .filter(
            ClassSchedule.user_id == current_user.id,
            ClassSchedule.deleted_at.is_(None),
            Course.deleted_at.is_(None),
        )
        .order_by(ClassSchedule.day_of_week, ClassSchedule.start_time)
        .all()
    )

    grid = {day: [] for day in range(7)}
    for entry in entries:
        grid[entry.day_of_week].append(entry)

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    now = datetime.now()
    upcoming = upcoming_classes(current_user.id, limit=5)
    today_classes = [
        {
            "label": f"{item['entry'].course.code} · {item['entry'].course.name}",
            "room": item["entry"].room or "",
            "start": item["starts_at"].isoformat(),
        }
        for item in upcoming
        if item["starts_at"].date() == now.date()
    ]

    # Used by the browser to warn about a clash before the form is submitted.
    schedule_json = [
        {
            "id": entry.id,
            "day": entry.day_of_week,
            "start": entry.start_time.strftime("%H:%M"),
            "end": entry.end_time.strftime("%H:%M"),
            "label": f"{entry.course.code} · {entry.course.name}",
        }
        for entry in entries
    ]

    return render_template(
        "sections/schedule.html",
        grid=grid,
        day_names=DAY_NAMES,
        today_index=now.weekday(),
        courses=courses,
        upcoming=upcoming,
        today_classes=today_classes,
        class_count=len(entries),
        schedule_json=schedule_json,
    )


@schedule_bp.route("/new", methods=["POST"])
@login_required
def create():
    entry = ClassSchedule(user_id=current_user.id)
    error = apply_form(entry, request.form)
    if error:
        flash(error, "danger")
        return redirect(url_for("schedule.index"))

    db.session.add(entry)
    db.session.commit()
    flash("Class meeting added to your timetable.", "success")
    return redirect(url_for("schedule.index"))


@schedule_bp.route("/<int:entry_id>/edit", methods=["POST"])
@login_required
def edit(entry_id):
    entry = owned_entry(entry_id)
    error = apply_form(entry, request.form)
    if error:
        flash(error, "danger")
        return redirect(url_for("schedule.index"))

    db.session.commit()
    flash("Class meeting updated.", "success")
    return redirect(url_for("schedule.index"))


@schedule_bp.route("/<int:entry_id>/delete", methods=["POST"])
@login_required
def delete(entry_id):
    entry = owned_entry(entry_id)
    entry.deleted_at = datetime.utcnow()
    db.session.commit()
    flash("Class meeting moved to Recently Deleted.", "info")
    return redirect(url_for("schedule.index"))
