from datetime import datetime, timedelta

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Course, StudySession, Task
from ..services import format_minutes, sort_tasks, study_overview

focus_bp = Blueprint("focus", __name__, url_prefix="/focus")


@focus_bp.route("/")
@login_required
def index():
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    tasks = sort_tasks(
        Task.query.filter_by(
            user_id=current_user.id, deleted_at=None, completed=False
        ).all()
    )
    sessions = (
        StudySession.query.filter_by(user_id=current_user.id)
        .order_by(StudySession.completed_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "sections/focus.html",
        courses=courses,
        tasks=tasks,
        sessions=sessions,
        overview=study_overview(current_user.id),
    )


@focus_bp.route("/complete", methods=["POST"])
@login_required
def complete():
    """Save a finished focus session (breaks are never recorded)."""

    payload = request.get_json(silent=True) or request.form

    try:
        duration = int(payload.get("duration_minutes", 0))
    except (TypeError, ValueError):
        duration = 0
    if duration < 1 or duration > 180:
        return jsonify({"ok": False, "error": "Invalid session length."}), 400

    course_id = payload.get("course_id")
    course = None
    if course_id:
        try:
            course = db.session.get(Course, int(course_id))
        except (TypeError, ValueError):
            course = None
        if (
            course is None
            or course.user_id != current_user.id
            or course.deleted_at is not None
        ):
            course = None

    started_at = None
    raw_start = payload.get("started_at")
    if raw_start:
        try:
            started_at = datetime.fromisoformat(raw_start.replace("Z", "+00:00"))
            started_at = started_at.replace(tzinfo=None)
        except ValueError:
            started_at = None
    if started_at is None or started_at > datetime.now():
        started_at = datetime.now() - timedelta(minutes=duration)

    source = payload.get("source")
    if source not in {"focus", "timer"}:
        source = "focus"

    session = StudySession(
        user_id=current_user.id,
        course_id=course.id if course else None,
        duration_minutes=duration,
        started_at=started_at,
        completed_at=datetime.now(),
        source=source,
    )
    db.session.add(session)
    db.session.commit()

    overview = study_overview(current_user.id)
    overview["ok"] = True
    overview["saved_label"] = format_minutes(duration)
    overview["course_code"] = course.code if course else None
    return jsonify(overview)


@focus_bp.route("/manual", methods=["POST"])
@login_required
def manual():
    try:
        duration = int(request.form.get("duration_minutes", 0))
    except (TypeError, ValueError):
        duration = 0

    if duration < 1 or duration > 1440:
        flash("Enter a manual study time between 1 and 1440 minutes.", "danger")
        return redirect(url_for("focus.index"))

    course = None
    course_id = request.form.get("course_id", type=int)
    if course_id:
        course = db.session.get(Course, course_id)
        if (
            course is None
            or course.user_id != current_user.id
            or course.deleted_at is not None
        ):
            course = None

    db.session.add(
        StudySession(
            user_id=current_user.id,
            course_id=course.id if course else None,
            duration_minutes=duration,
            started_at=datetime.now() - timedelta(minutes=duration),
            completed_at=datetime.now(),
            source="manual",
        )
    )
    db.session.commit()
    flash(f"Logged {format_minutes(duration)} of study time.", "success")
    return redirect(url_for("focus.index"))
