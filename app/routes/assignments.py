from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..academics import (
    ASSESSMENT_CATEGORIES,
    ASSESSMENT_CATEGORY_IDS,
    ASSESSMENT_CATEGORY_NAMES,
    ASSESSMENT_STATUSES,
    ASSESSMENT_STATUS_IDS,
    ASSESSMENT_STATUS_NAMES,
    assessment_rows,
)
from ..extensions import db
from ..models import Assessment, Course, Task

assignments_bp = Blueprint("assignments", __name__, url_prefix="/assignments")

PRIORITIES = {"high": "High", "medium": "Medium", "low": "Low"}
SCOPES = {"upcoming", "completed", "overdue", "all"}
SORTS = {"deadline", "course", "category", "priority"}
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


def owned_assessment(assessment_id: int) -> Assessment:
    assessment = db.session.get(Assessment, assessment_id)
    if assessment is None or assessment.user_id != current_user.id:
        abort(404)
    return assessment


def active_course(course_id):
    if not course_id:
        return None
    course = db.session.get(Course, int(course_id))
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        return None
    return course


def parse_due(value: str):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def normalize_link(value: str):
    value = (value or "").strip()
    if not value:
        return None
    if not value.startswith(("http://", "https://")):
        value = f"https://{value}"
    return value[:1000]


def apply_form(assessment: Assessment, form) -> str | None:
    title = form.get("title", "").strip()
    if not title:
        return "Give this assessment a title."
    if len(title) > 200:
        return "That title is too long (200 characters max)."

    category = form.get("category", "assignment")
    if category not in ASSESSMENT_CATEGORY_IDS:
        category = "assignment"

    status = form.get("status", "not_started")
    if status not in ASSESSMENT_STATUS_IDS:
        status = "not_started"

    priority = form.get("priority", "medium")
    if priority not in PRIORITIES:
        priority = "medium"

    due_at = parse_due(form.get("due_at", ""))
    if form.get("due_at") and due_at is None:
        return "Enter a valid due date and time."

    course = active_course(form.get("course_id"))
    if form.get("course_id") and course is None:
        return "That course is not available."

    try:
        reminder = max(0, min(10080, int(form.get("reminder_minutes", 0))))
    except (TypeError, ValueError):
        reminder = 0

    assessment.title = title
    assessment.description = form.get("description", "").strip()[:8000] or None
    assessment.category = category
    assessment.status = status
    assessment.priority = priority
    assessment.due_at = due_at
    assessment.course_id = course.id if course else None
    assessment.link_url = normalize_link(form.get("link_url", ""))
    assessment.reminder_minutes = reminder
    _sync_status(assessment)
    return None


def _sync_status(assessment: Assessment) -> None:
    if assessment.status == "completed":
        if assessment.completed_at is None:
            assessment.completed_at = datetime.utcnow()
        if assessment.task is not None:
            assessment.task.completed = True
            assessment.task.completed_at = assessment.completed_at
    else:
        assessment.completed_at = None
        if assessment.task is not None:
            assessment.task.completed = False
            assessment.task.completed_at = None


def _create_linked_task(assessment: Assessment) -> Task:
    task = Task(
        user_id=current_user.id,
        course_id=assessment.course_id,
        title=assessment.title,
        description=assessment.description,
        deadline=assessment.due_at,
        priority=assessment.priority,
        completed=assessment.status == "completed",
        completed_at=assessment.completed_at,
    )
    db.session.add(task)
    db.session.flush()
    return task


def _sync_linked_task(assessment: Assessment) -> None:
    task = assessment.task
    if task is None:
        return
    task.title = assessment.title
    task.course_id = assessment.course_id
    task.description = assessment.description
    task.deadline = assessment.due_at
    task.priority = assessment.priority
    task.completed = assessment.status == "completed"
    task.completed_at = assessment.completed_at


@assignments_bp.route("/")
@login_required
def index():
    scope = request.args.get("scope", "upcoming")
    if scope not in SCOPES:
        scope = "upcoming"
    sort = request.args.get("sort", "deadline")
    if sort not in SORTS:
        sort = "deadline"
    search = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    if category not in ASSESSMENT_CATEGORY_IDS:
        category = ""

    rows = assessment_rows(current_user.id)
    all_rows = list(rows)

    if search:
        needle = search.lower()
        rows = [
            row
            for row in rows
            if needle in (row.title or "").lower()
            or needle in (row.description or "").lower()
        ]
    if category:
        rows = [row for row in rows if row.category == category]
    if scope == "completed":
        rows = [row for row in rows if row.status == "completed"]
    elif scope == "overdue":
        rows = [row for row in rows if row.state == "overdue"]
    elif scope == "upcoming":
        rows = [row for row in rows if row.status != "completed"]
    else:
        scope = "all"

    if sort == "course":
        rows.sort(key=lambda row: ((row.course.code if row.course else "~"), row.due_at or datetime.max))
    elif sort == "category":
        rows.sort(key=lambda row: (row.category, row.due_at or datetime.max))
    elif sort == "priority":
        rows.sort(key=lambda row: (PRIORITY_RANK.get(row.priority, 3), row.due_at or datetime.max))
    else:
        rows.sort(key=lambda row: (row.due_at is None, row.due_at or datetime.max))

    counts = {
        "all": len(all_rows),
        "upcoming": sum(1 for row in all_rows if row.status != "completed"),
        "completed": sum(1 for row in all_rows if row.status == "completed"),
        "overdue": sum(1 for row in all_rows if row.state == "overdue"),
    }

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )

    return render_template(
        "sections/assignments.html",
        rows=rows,
        counts=counts,
        scope=scope,
        sort=sort,
        search=search,
        category=category,
        courses=courses,
        categories=ASSESSMENT_CATEGORIES,
        statuses=ASSESSMENT_STATUSES,
        priorities=PRIORITIES,
        category_names=ASSESSMENT_CATEGORY_NAMES,
        status_names=ASSESSMENT_STATUS_NAMES,
        now=datetime.now(),
    )


@assignments_bp.route("/new", methods=["POST"])
@login_required
def create():
    assessment = Assessment(user_id=current_user.id)
    error = apply_form(assessment, request.form)
    if error:
        flash(error, "danger")
        return redirect(url_for("assignments.index"))

    if request.form.get("create_task") == "on":
        assessment.task = _create_linked_task(assessment)

    db.session.add(assessment)
    db.session.commit()
    flash("Assignment or exam added to your tracker.", "success")
    return redirect(url_for("assignments.index", scope=request.form.get("scope") or "upcoming"))


@assignments_bp.route("/<int:assessment_id>/edit", methods=["POST"])
@login_required
def edit(assessment_id):
    assessment = owned_assessment(assessment_id)
    if assessment.deleted_at is not None:
        flash("Restore this assessment before editing it.", "warning")
        return redirect(url_for("trash.index"))

    error = apply_form(assessment, request.form)
    if error:
        flash(error, "danger")
        return redirect(request.form.get("next") or url_for("assignments.index"))

    if assessment.task is None and request.form.get("create_task") == "on":
        assessment.task = _create_linked_task(assessment)
    else:
        _sync_linked_task(assessment)

    db.session.commit()
    flash("Assessment updated.", "success")
    return redirect(request.form.get("next") or url_for("assignments.index"))


@assignments_bp.route("/<int:assessment_id>/status", methods=["POST"])
@login_required
def status(assessment_id):
    assessment = owned_assessment(assessment_id)
    if assessment.deleted_at is not None:
        abort(404)

    new_status = request.form.get("status", "not_started")
    if new_status in ASSESSMENT_STATUS_IDS:
        assessment.status = new_status
        _sync_status(assessment)
        db.session.commit()
    return redirect(request.form.get("next") or url_for("assignments.index"))


@assignments_bp.route("/<int:assessment_id>/delete", methods=["POST"])
@login_required
def delete(assessment_id):
    assessment = owned_assessment(assessment_id)
    if assessment.deleted_at is None:
        assessment.deleted_at = datetime.utcnow()
        db.session.commit()
        flash("Assessment moved to Recently Deleted.", "info")
    return redirect(request.form.get("next") or url_for("assignments.index"))
