from datetime import datetime

from flask import Blueprint, redirect, render_template, url_for
from flask_login import current_user, login_required

from ..academics import assessment_rows, goal_summary
from ..models import Course, Task
from ..services import (
    pending_task_count,
    sort_tasks,
    study_overview,
    upcoming_classes,
)

main_bp = Blueprint("main", __name__)


@main_bp.route("/healthz")
def healthz():
    """Lightweight health check for Render."""
    return {"status": "ok"}


@main_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return render_template("main/index.html")


@main_bp.route("/dashboard")
@login_required
def dashboard():
    now = datetime.now()
    overview = study_overview(current_user.id)

    pending = sort_tasks(
        Task.query.filter_by(
            user_id=current_user.id, deleted_at=None, completed=False
        ).all()
    )

    upcoming_assessments = [
        row
        for row in assessment_rows(current_user.id)
        if row.status != "completed"
    ][:5]
    goals = goal_summary(current_user.id, now.date())

    return render_template(
        "main/dashboard.html",
        today=f"{now:%A, %B} {now.day}",
        overview=overview,
        upcoming=upcoming_classes(current_user.id, limit=3),
        pending=pending[:5],
        pending_count=pending_task_count(current_user.id),
        upcoming_assessments=upcoming_assessments,
        goals=goals,
        courses=Course.query.filter_by(
            user_id=current_user.id, deleted_at=None
        )
        .order_by(Course.code)
        .all(),
    )
