from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..clock import utcnow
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
    """Return another active meeting that overlaps the proposed time, if any.

    Algorithm: interval-overlap test, which is two comparisons instead of
    checking every minute of the day. Two intervals overlap when one starts
    before the other ends and ends after the other starts.

    Input: the proposed day, start and end. Process: one filtered query for the
    same weekday. Output: the first conflicting meeting, or None.
    Complexity: O(m) for the m meetings on that weekday, with the filter pushed
    into the database; O(1) extra space.
    """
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


def _selected_days(form) -> list[int]:
    """Weekdays chosen by the create form (multi-select or legacy single)."""
    raw = [value for value in form.getlist("days") if str(value).strip()]
    if not raw:
        single = form.get("day_of_week")
        if single not in (None, ""):
            raw = [single]
    days = []
    for value in raw:
        try:
            day = int(value)
        except (TypeError, ValueError):
            continue
        if day in range(7) and day not in days:
            days.append(day)
    return sorted(days)


def _payload(form):
    course_id = form.get("course_id", type=int)
    course = db.session.get(Course, course_id) if course_id else None
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        return None, "Choose one of your active courses."

    start = parse_time(form.get("start_time", ""))
    end = parse_time(form.get("end_time", ""))
    if start is None or end is None:
        return None, "Enter a valid start and end time."
    if start >= end:
        return None, "The end time must be after the start time."

    return {
        "course": course,
        "start": start,
        "end": end,
        "instructor": form.get("instructor", "").strip()[:120] or None,
        "room": form.get("room", "").strip()[:120] or None,
    }, None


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
    days = _selected_days(request.form)
    if not days:
        flash("Choose at least one weekday for this class.", "danger")
        return redirect(url_for("schedule.index"))

    data, error = _payload(request.form)
    if error:
        flash(error, "danger")
        return redirect(url_for("schedule.index"))

    probe = ClassSchedule(user_id=current_user.id)
    accepted = []
    for day in days:
        conflict = overlapping_entry(probe, day, data["start"], data["end"])
        if conflict is not None:
            flash(conflict_message(probe, day, data["start"], data["end"]), "danger")
            return redirect(url_for("schedule.index"))

        for other_day, other_start, other_end, label in accepted:
            if (
                other_day == day
                and data["start"] < other_end
                and data["end"] > other_start
            ):
                flash(
                    f"This overlaps with {label} on {DAY_NAMES[day]} from "
                    f"{other_start.strftime('%H:%M')} to {other_end.strftime('%H:%M')}. "
                    "Choose a different time.",
                    "danger",
                )
                return redirect(url_for("schedule.index"))

        accepted.append(
            (
                day,
                data["start"],
                data["end"],
                f"{data['course'].code} · {data['course'].name}",
            )
        )

    for day in days:
        db.session.add(
            ClassSchedule(
                user_id=current_user.id,
                course_id=data["course"].id,
                day_of_week=day,
                start_time=data["start"],
                end_time=data["end"],
                instructor=data["instructor"],
                room=data["room"],
            )
        )
    db.session.commit()

    if len(days) == 1:
        flash("Class meeting added to your timetable.", "success")
    else:
        flash(
            f"{len(days)} class meetings added to {data['course'].code} "
            "without creating duplicate courses.",
            "success",
        )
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
    entry.deleted_at = utcnow()
    db.session.commit()
    flash("Class meeting moved to Recently Deleted.", "info")
    return redirect(url_for("schedule.index"))
