from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..academics import (
    GOAL_KINDS,
    GOAL_KIND_IDS,
    goal_history,
    goal_summary,
)
from ..extensions import db
from ..models import Assessment, StudyGoal

goals_bp = Blueprint("goals", __name__, url_prefix="/goals")


def _anchor():
    raw = request.args.get("date", "")
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return date.today()


def _date_from(form, key="goal_date"):
    try:
        return datetime.strptime(form.get(key, ""), "%Y-%m-%d").date()
    except ValueError:
        return date.today()


@goals_bp.route("/")
@login_required
def index():
    anchor = _anchor()
    summary = goal_summary(current_user.id, anchor)
    history = goal_history(current_user.id, days=7, end_day=anchor)

    assessments = (
        Assessment.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Assessment.due_at.is_(None), Assessment.due_at.asc())
        .all()
    )

    return render_template(
        "sections/goals.html",
        anchor=anchor,
        today=date.today(),
        summary=summary,
        history=history,
        goal_kinds=GOAL_KINDS,
        assessments=assessments,
        prev_date=(anchor - timedelta(days=1)).isoformat(),
        next_date=(anchor + timedelta(days=1)).isoformat(),
    )


@goals_bp.route("/new", methods=["POST"])
@login_required
def create():
    goal_date = _date_from(request.form)
    kind = request.form.get("kind", "")
    if kind not in GOAL_KIND_IDS:
        flash("Choose a valid goal type.", "danger")
        return redirect(url_for("goals.index", date=goal_date.isoformat()))

    try:
        target = float(request.form.get("target", 0))
    except (TypeError, ValueError):
        target = 0
    if target <= 0 or target > 100000:
        flash("Enter a positive target for this goal.", "danger")
        return redirect(url_for("goals.index", date=goal_date.isoformat()))

    assessment_id = request.form.get("assessment_id", type=int)
    assessment = None
    if kind == "assessment" and assessment_id:
        assessment = db.session.get(Assessment, assessment_id)
        if (
            assessment is None
            or assessment.user_id != current_user.id
            or assessment.deleted_at is not None
        ):
            flash("That academic requirement is not available.", "danger")
            return redirect(url_for("goals.index", date=goal_date.isoformat()))

    existing = StudyGoal.query.filter_by(
        user_id=current_user.id,
        goal_date=goal_date,
        kind=kind,
        assessment_id=assessment.id if assessment else None,
    ).first()
    if existing:
        existing.target = target
        flash("Daily goal updated.", "success")
    else:
        db.session.add(
            StudyGoal(
                user_id=current_user.id,
                goal_date=goal_date,
                kind=kind,
                target=target,
                assessment_id=assessment.id if assessment else None,
            )
        )
        flash("Daily goal added.", "success")

    db.session.commit()
    return redirect(url_for("goals.index", date=goal_date.isoformat()))


@goals_bp.route("/<int:goal_id>/delete", methods=["POST"])
@login_required
def delete(goal_id):
    goal = db.session.get(StudyGoal, goal_id)
    if goal is None or goal.user_id != current_user.id:
        abort(404)
    day = goal.goal_date
    db.session.delete(goal)
    db.session.commit()
    flash("Daily goal removed. Past progress records stay in the database.", "info")
    return redirect(url_for("goals.index", date=day.isoformat()))
