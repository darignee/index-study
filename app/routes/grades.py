from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..academics import (
    ensure_grade_settings,
    grade_summary,
    target_grade_estimate,
)
from ..extensions import db
from ..models import Course, GradeCategory, GradeEntry, GradeSettings

grades_bp = Blueprint("grades", __name__, url_prefix="/grades")

METHODS = {"weighted", "points"}


def owned_course(course_id: int) -> Course:
    course = db.session.get(Course, course_id)
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        abort(404)
    return course


def owned_settings(course_id: int) -> GradeSettings:
    course = owned_course(course_id)
    settings = ensure_grade_settings(current_user.id, course)
    return settings


def owned_entry(settings: GradeSettings, entry_id: int) -> GradeEntry:
    entry = db.session.get(GradeEntry, entry_id)
    if entry is None or entry.settings_id != settings.id:
        abort(404)
    return entry


def _float(value):
    value = (value or "").strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def _date(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@grades_bp.route("/")
@login_required
def index():
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    settings_map = {
        settings.course_id: settings
        for settings in GradeSettings.query.filter_by(user_id=current_user.id).all()
    }
    rows = []
    for course in courses:
        settings = settings_map.get(course.id)
        summary = grade_summary(settings) if settings else None
        rows.append({"course": course, "settings": settings, "summary": summary})

    configured = [row for row in rows if row["summary"] and row["summary"].current is not None]
    average = (
        round(sum(row["summary"].current for row in configured) / len(configured), 2)
        if configured
        else None
    )

    return render_template(
        "sections/grades.html", rows=rows, average=average, configured=len(configured)
    )


@grades_bp.route("/<int:course_id>")
@login_required
def detail(course_id):
    course = owned_course(course_id)
    settings = owned_settings(course_id)
    db.session.commit()

    summary = grade_summary(settings)

    target_raw = request.args.get("target", "").strip()
    target = _float(target_raw)
    remaining_weight = _float(request.args.get("remaining_weight", ""))
    remaining_points = _float(request.args.get("remaining_points", ""))
    estimate = None
    if target_raw:
        estimate = target_grade_estimate(
            settings,
            summary,
            target,
            remaining_weight=remaining_weight,
            remaining_points=remaining_points,
        )

    return render_template(
        "sections/grade_detail.html",
        course=course,
        settings=settings,
        summary=summary,
        estimate=estimate,
        target_raw=target_raw,
        remaining_weight=remaining_weight,
        remaining_points=remaining_points,
    )


@grades_bp.route("/<int:course_id>/settings", methods=["POST"])
@login_required
def update_settings(course_id):
    settings = owned_settings(course_id)
    method = request.form.get("method", "weighted")
    if method not in METHODS:
        method = "weighted"
    settings.method = method
    settings.target_grade = _float(request.form.get("target_grade"))
    if settings.target_grade is not None:
        settings.target_grade = max(0, min(100, settings.target_grade))
    db.session.commit()
    flash("Grading method and target saved.", "success")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/categories", methods=["POST"])
@login_required
def add_category(course_id):
    settings = owned_settings(course_id)
    name = request.form.get("name", "").strip()
    weight = _float(request.form.get("weight")) or 0
    if not name:
        flash("Give the category a name.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if weight < 0 or weight > 100:
        flash("A category weight must be between 0 and 100.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    total = sum(float(category.weight or 0) for category in settings.categories)
    if total + weight > 100.0001:
        flash(
            f"Category weights cannot exceed 100%. You already assigned {total:g}%.",
            "danger",
        )
        return redirect(url_for("grades.detail", course_id=course_id))

    db.session.add(
        GradeCategory(
            settings_id=settings.id,
            name=name[:60],
            weight=weight,
            position=len(settings.categories),
        )
    )
    db.session.commit()
    flash("Grading category added.", "success")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/categories/<int:category_id>/edit", methods=["POST"])
@login_required
def edit_category(course_id, category_id):
    settings = owned_settings(course_id)
    category = db.session.get(GradeCategory, category_id)
    if category is None or category.settings_id != settings.id:
        abort(404)

    name = request.form.get("name", "").strip()
    weight = _float(request.form.get("weight"))
    if not name or weight is None:
        flash("Enter a category name and weight.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if weight < 0 or weight > 100:
        flash("A category weight must be between 0 and 100.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    total = sum(
        float(other.weight or 0)
        for other in settings.categories
        if other.id != category.id
    )
    if total + weight > 100.0001:
        flash(f"Category weights cannot exceed 100%.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    category.name = name[:60]
    category.weight = weight
    db.session.commit()
    flash("Category updated.", "success")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/categories/<int:category_id>/delete", methods=["POST"])
@login_required
def delete_category(course_id, category_id):
    settings = owned_settings(course_id)
    category = db.session.get(GradeCategory, category_id)
    if category is None or category.settings_id != settings.id:
        abort(404)
    GradeEntry.query.filter_by(category_id=category.id).update({"category_id": None})
    db.session.delete(category)
    db.session.commit()
    flash("Category removed. Its entries are now uncategorized.", "info")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/entries", methods=["POST"])
@login_required
def add_entry(course_id):
    settings = owned_settings(course_id)
    name = request.form.get("name", "").strip()
    if not name:
        flash("Give the assessment a name.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    score = _float(request.form.get("score"))
    total = _float(request.form.get("total"))
    weight = _float(request.form.get("weight"))
    if score is not None and (total is None or total <= 0):
        flash("Enter a total possible score greater than zero.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if score is not None and score < 0:
        flash("A score cannot be negative.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if weight is not None and (weight <= 0 or weight > 100):
        flash("An entry weight must be greater than 0 and at most 100.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    category_id = request.form.get("category_id", type=int)
    if category_id:
        category = db.session.get(GradeCategory, category_id)
        if category is None or category.settings_id != settings.id:
            category_id = None

    db.session.add(
        GradeEntry(
            settings_id=settings.id,
            category_id=category_id,
            name=name[:160],
            score=score,
            total=total,
            weight=weight,
            assessment_date=_date(request.form.get("assessment_date")),
        )
    )
    db.session.commit()
    flash("Grade entry added.", "success")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/entries/<int:entry_id>/edit", methods=["POST"])
@login_required
def edit_entry(course_id, entry_id):
    settings = owned_settings(course_id)
    entry = owned_entry(settings, entry_id)

    name = request.form.get("name", "").strip()
    if not name:
        flash("Give the assessment a name.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    score = _float(request.form.get("score"))
    total = _float(request.form.get("total"))
    weight = _float(request.form.get("weight"))
    if score is not None and (total is None or total <= 0):
        flash("Enter a total possible score greater than zero.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if score is not None and score < 0:
        flash("A score cannot be negative.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))
    if weight is not None and (weight <= 0 or weight > 100):
        flash("An entry weight must be greater than 0 and at most 100.", "danger")
        return redirect(url_for("grades.detail", course_id=course_id))

    category_id = request.form.get("category_id", type=int)
    if category_id:
        category = db.session.get(GradeCategory, category_id)
        if category is None or category.settings_id != settings.id:
            category_id = None

    entry.name = name[:160]
    entry.score = score
    entry.total = total
    entry.weight = weight
    entry.category_id = category_id
    entry.assessment_date = _date(request.form.get("assessment_date"))
    db.session.commit()
    flash("Grade entry updated.", "success")
    return redirect(url_for("grades.detail", course_id=course_id))


@grades_bp.route("/<int:course_id>/entries/<int:entry_id>/delete", methods=["POST"])
@login_required
def delete_entry(course_id, entry_id):
    settings = owned_settings(course_id)
    entry = owned_entry(settings, entry_id)
    db.session.delete(entry)
    db.session.commit()
    flash("Grade entry deleted.", "info")
    return redirect(url_for("grades.detail", course_id=course_id))
