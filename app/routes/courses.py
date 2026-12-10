from datetime import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from flask_login import current_user, login_required

from ..appearance import COURSE_COLOR_IDS
from ..extensions import db
from ..models import Course, CourseResource, StudySession, Task
from ..services import format_minutes, sort_tasks
from ..uploads import delete_upload, save_upload

courses_bp = Blueprint("courses", __name__, url_prefix="/courses")

DEFAULT_COLOR = "#52525b"


def owned_course(course_id: int) -> Course:
    course = db.session.get(Course, course_id)
    if course is None or course.user_id != current_user.id:
        abort(404)
    return course


def course_payload(form) -> dict:
    name = form.get("name", "").strip()
    code = form.get("code", "").strip().upper()
    color = form.get("color", DEFAULT_COLOR)
    if color not in COURSE_COLOR_IDS:
        color = DEFAULT_COLOR
    return {"name": name, "code": code, "color": color}


@courses_bp.route("/")
@login_required
def index():
    courses = (
        Course.query.filter_by(user_id=current_user.id)
        .order_by(Course.code.asc())
        .all()
    )

    stats = {}
    for course in courses:
        minutes = (
            db.session.query(db.func.coalesce(db.func.sum(StudySession.duration_minutes), 0))
            .filter(StudySession.course_id == course.id)
            .scalar()
        )
        stats[course.id] = {
            "open_tasks": Task.query.filter_by(
                course_id=course.id, completed=False, deleted_at=None
            ).count(),
            "resources": len(course.resources),
            "sessions": StudySession.query.filter_by(course_id=course.id).count(),
            "minutes": int(minutes or 0),
            "minutes_label": format_minutes(int(minutes or 0)),
        }

    return render_template("sections/courses.html", courses=courses, stats=stats)


@courses_bp.route("/new", methods=["POST"])
@login_required
def create():
    data = course_payload(request.form)
    if not data["name"] or not data["code"]:
        flash("A course needs both a name and a code.", "danger")
        return redirect(url_for("courses.index"))

    db.session.add(Course(user_id=current_user.id, **data))
    db.session.commit()
    flash(f"Course {data['code']} added.", "success")
    return redirect(url_for("courses.index"))


@courses_bp.route("/<int:course_id>")
@login_required
def detail(course_id):
    course = owned_course(course_id)

    tasks = sort_tasks(
        Task.query.filter_by(course_id=course.id, deleted_at=None).all()
    )
    open_tasks = [task for task in tasks if not task.completed]
    done_tasks = [task for task in tasks if task.completed]

    sessions = (
        StudySession.query.filter_by(course_id=course.id)
        .order_by(StudySession.completed_at.desc())
        .limit(12)
        .all()
    )
    total_minutes = (
        db.session.query(db.func.coalesce(db.func.sum(StudySession.duration_minutes), 0))
        .filter(StudySession.course_id == course.id)
        .scalar()
        or 0
    )

    return render_template(
        "sections/course_detail.html",
        course=course,
        open_tasks=open_tasks,
        done_tasks=done_tasks,
        sessions=sessions,
        total_minutes=int(total_minutes),
        total_label=format_minutes(int(total_minutes)),
        today=datetime.now(),
    )


@courses_bp.route("/<int:course_id>/edit", methods=["POST"])
@login_required
def edit(course_id):
    course = owned_course(course_id)
    data = course_payload(request.form)
    if not data["name"] or not data["code"]:
        flash("A course needs both a name and a code.", "danger")
        return redirect(url_for("courses.detail", course_id=course.id))

    course.name = data["name"]
    course.code = data["code"]
    course.color = data["color"]
    db.session.commit()
    flash("Course updated.", "success")
    return redirect(url_for("courses.detail", course_id=course.id))


@courses_bp.route("/<int:course_id>/delete", methods=["POST"])
@login_required
def delete(course_id):
    course = owned_course(course_id)

    for resource in course.resources:
        delete_upload(course.id, resource.stored_name)

    # Tasks and study sessions survive; they simply lose the course link.
    Task.query.filter_by(course_id=course.id).update({"course_id": None})
    StudySession.query.filter_by(course_id=course.id).update({"course_id": None})

    db.session.delete(course)
    db.session.commit()
    flash("Course deleted. Its tasks and study sessions were kept.", "info")
    return redirect(url_for("courses.index"))


@courses_bp.route("/<int:course_id>/resources", methods=["POST"])
@login_required
def add_resource(course_id):
    course = owned_course(course_id)
    title = request.form.get("title", "").strip()
    kind = request.form.get("kind", "link")
    upload = request.files.get("file")

    if not title:
        flash("Give the resource a title.", "danger")
        return redirect(url_for("courses.detail", course_id=course.id))

    try:
        if kind == "file":
            if not upload or not upload.filename:
                flash("Choose a file to upload.", "danger")
                return redirect(url_for("courses.detail", course_id=course.id))
            original, stored = save_upload(upload, course.id)
            resource = CourseResource(
                course_id=course.id,
                title=title,
                kind="file",
                file_name=original,
                stored_name=stored,
            )
        else:
            link = request.form.get("link_url", "").strip()
            if not link:
                flash("Add a link for this resource.", "danger")
                return redirect(url_for("courses.detail", course_id=course.id))
            if not link.startswith(("http://", "https://")):
                link = f"https://{link}"
            resource = CourseResource(
                course_id=course.id, title=title, kind="link", link_url=link
            )
    except ValueError as error:
        flash(str(error), "danger")
        return redirect(url_for("courses.detail", course_id=course.id))

    db.session.add(resource)
    db.session.commit()
    flash("Resource added.", "success")
    return redirect(url_for("courses.detail", course_id=course.id))


@courses_bp.route("/<int:course_id>/resources/<int:resource_id>/delete", methods=["POST"])
@login_required
def delete_resource(course_id, resource_id):
    course = owned_course(course_id)
    resource = db.session.get(CourseResource, resource_id)
    if resource is None or resource.course_id != course.id:
        abort(404)

    delete_upload(course.id, resource.stored_name)
    db.session.delete(resource)
    db.session.commit()
    flash("Resource removed.", "info")
    return redirect(url_for("courses.detail", course_id=course.id))


@courses_bp.route("/<int:course_id>/resources/<int:resource_id>/download")
@login_required
def download_resource(course_id, resource_id):
    course = owned_course(course_id)
    resource = db.session.get(CourseResource, resource_id)
    if resource is None or resource.course_id != course.id or not resource.stored_name:
        abort(404)
    folder = f"{current_app.instance_path}/uploads/{course.id}"
    return send_from_directory(
        folder, resource.stored_name, as_attachment=True, download_name=resource.file_name
    )
