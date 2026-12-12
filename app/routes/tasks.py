from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Course, Subtask, Task
from ..services import sort_tasks, trash_items
from ..trash import purge_all as purge_all_trash

tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")

PRIORITIES = {"high": "High", "medium": "Medium", "low": "Low"}


def owned_task(task_id: int) -> Task:
    task = db.session.get(Task, task_id)
    if task is None or task.user_id != current_user.id:
        abort(404)
    return task


def owned_subtask(task_id: int, subtask_id: int) -> Subtask:
    task = owned_task(task_id)
    subtask = db.session.get(Subtask, subtask_id)
    if subtask is None or subtask.task_id != task.id:
        abort(404)
    return subtask


def parse_deadline(value: str):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return None


def apply_form(task: Task, form) -> str | None:
    title = form.get("title", "").strip()
    if not title:
        return "A task needs a title."
    if len(title) > 200:
        return "That title is too long (200 characters max)."

    priority = form.get("priority", "medium")
    if priority not in PRIORITIES:
        priority = "medium"

    course_id = form.get("course_id", type=int)
    course = None
    if course_id:
        course = db.session.get(Course, course_id)
        if (
            course is None
            or course.user_id != current_user.id
            or course.deleted_at is not None
        ):
            return "That course is not available."

    deadline = parse_deadline(form.get("deadline", ""))
    if form.get("deadline") and deadline is None:
        return "Enter a valid deadline."

    task.title = title
    task.description = form.get("description", "").strip()[:5000] or None
    task.priority = priority
    task.course_id = course.id if course else None
    task.deadline = deadline
    return None


@tasks_bp.route("/")
@login_required
def index():
    course_id = request.args.get("course_id", type=int)
    selected_course = None
    if course_id:
        selected_course = db.session.get(Course, course_id)
        if (
            selected_course is None
            or selected_course.user_id != current_user.id
            or selected_course.deleted_at is not None
        ):
            selected_course = None

    query = Task.query.filter_by(user_id=current_user.id, deleted_at=None)
    if selected_course:
        query = query.filter_by(course_id=selected_course.id)
    tasks = sort_tasks(query.all())

    pinned = [t for t in tasks if not t.completed and t.priority == "high"]
    others = [t for t in tasks if not t.completed and t.priority != "high"]
    completed = [t for t in tasks if t.completed]
    completed.sort(key=lambda t: t.completed_at or datetime.min, reverse=True)

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    deleted_count = len(trash_items(current_user.id))

    return render_template(
        "sections/tasks.html",
        pinned=pinned,
        others=others,
        completed=completed,
        courses=courses,
        selected_course=selected_course,
        deleted_count=deleted_count,
        priorities=PRIORITIES,
        now=datetime.now(),
    )


@tasks_bp.route("/new", methods=["POST"])
@login_required
def create():
    task = Task(user_id=current_user.id)
    error = apply_form(task, request.form)
    if error:
        flash(error, "danger")
        return redirect(url_for("tasks.index"))

    db.session.add(task)
    db.session.commit()
    flash("Task added.", "success")
    return redirect(url_for("tasks.index"))


@tasks_bp.route("/<int:task_id>/edit", methods=["POST"])
@login_required
def edit(task_id):
    task = owned_task(task_id)
    if task.deleted_at is not None:
        flash("Restore this task before editing it.", "warning")
        return redirect(url_for("tasks.deleted"))

    error = apply_form(task, request.form)
    if error:
        flash(error, "danger")
    else:
        db.session.commit()
        flash("Task updated.", "success")
    return redirect(request.form.get("next") or url_for("tasks.index"))


@tasks_bp.route("/<int:task_id>/complete", methods=["POST"])
@login_required
def complete(task_id):
    task = owned_task(task_id)
    if task.deleted_at is not None:
        abort(404)

    task.completed = not task.completed
    task.completed_at = datetime.utcnow() if task.completed else None
    db.session.commit()
    return redirect(request.form.get("next") or url_for("tasks.index"))


@tasks_bp.route("/<int:task_id>/delete", methods=["POST"])
@login_required
def delete(task_id):
    task = owned_task(task_id)
    if task.deleted_at is None:
        task.deleted_at = datetime.utcnow()
        db.session.commit()
        flash("Task moved to Recently Deleted.", "info")
    return redirect(request.form.get("next") or url_for("tasks.index"))


# ---------- Subtasks ----------
# Completing a subtask never changes the main task's completion status.


def _subtask_back(fallback):
    target = request.form.get("next")
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return fallback


@tasks_bp.route("/<int:task_id>/subtasks", methods=["POST"])
@login_required
def add_subtask(task_id):
    task = owned_task(task_id)
    if task.deleted_at is not None:
        abort(404)

    title = request.form.get("title", "").strip()
    if not title:
        flash("A subtask needs a title.", "danger")
    elif len(title) > 200:
        flash("That subtask title is too long (200 characters max).", "danger")
    else:
        position = (
            db.session.query(db.func.coalesce(db.func.max(Subtask.position), -1))
            .filter(Subtask.task_id == task.id)
            .scalar()
            + 1
        )
        db.session.add(
            Subtask(task_id=task.id, title=title, position=position)
        )
        db.session.commit()

    return redirect(_subtask_back(url_for("tasks.index")))


@tasks_bp.route("/<int:task_id>/subtasks/<int:subtask_id>/toggle", methods=["POST"])
@login_required
def toggle_subtask(task_id, subtask_id):
    subtask = owned_subtask(task_id, subtask_id)
    if subtask.task.deleted_at is not None:
        abort(404)

    subtask.completed = not subtask.completed
    subtask.completed_at = datetime.utcnow() if subtask.completed else None
    db.session.commit()
    return redirect(_subtask_back(url_for("tasks.index")))


@tasks_bp.route("/<int:task_id>/subtasks/<int:subtask_id>/edit", methods=["POST"])
@login_required
def edit_subtask(task_id, subtask_id):
    subtask = owned_subtask(task_id, subtask_id)
    if subtask.task.deleted_at is not None:
        abort(404)

    title = request.form.get("title", "").strip()
    if not title:
        flash("A subtask needs a title.", "danger")
    elif len(title) > 200:
        flash("That subtask title is too long (200 characters max).", "danger")
    else:
        subtask.title = title
        db.session.commit()
    return redirect(_subtask_back(url_for("tasks.index")))


@tasks_bp.route("/<int:task_id>/subtasks/<int:subtask_id>/delete", methods=["POST"])
@login_required
def delete_subtask(task_id, subtask_id):
    subtask = owned_subtask(task_id, subtask_id)
    if subtask.task.deleted_at is not None:
        abort(404)

    db.session.delete(subtask)
    db.session.commit()
    flash("Subtask removed. The main task was not changed.", "info")
    return redirect(_subtask_back(url_for("tasks.index")))


@tasks_bp.route("/deleted")
@login_required
def deleted():
    return render_template(
        "sections/recently_deleted.html", items=trash_items(current_user.id)
    )


@tasks_bp.route("/<int:task_id>/restore", methods=["POST"])
@login_required
def restore(task_id):
    task = owned_task(task_id)
    if task.deleted_at is not None:
        task.deleted_at = None
        db.session.commit()
        flash("Task restored to your list.", "success")
    return redirect(url_for("tasks.deleted"))


@tasks_bp.route("/<int:task_id>/purge", methods=["POST"])
@login_required
def purge(task_id):
    task = owned_task(task_id)
    if task.deleted_at is None:
        flash("Only deleted tasks can be permanently removed.", "warning")
        return redirect(url_for("tasks.index"))

    db.session.delete(task)
    db.session.commit()
    flash("Task permanently deleted.", "info")
    return redirect(url_for("tasks.deleted"))


@tasks_bp.route("/deleted/clear", methods=["POST"])
@login_required
def purge_all():
    count = purge_all_trash(current_user.id)
    db.session.commit()
    flash(f"{count} item(s) permanently removed.", "info")
    return redirect(url_for("tasks.deleted"))
