from datetime import datetime

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from ..clock import utcnow
from ..extensions import db
from ..models import Course, Note
from ..rich_text import sanitize_note_html

notes_bp = Blueprint("notes", __name__, url_prefix="/notes")


def owned_note(note_id: int, include_deleted: bool = False) -> Note:
    note = db.session.get(Note, note_id)
    if note is None or note.user_id != current_user.id:
        abort(404)
    if note.deleted_at is not None and not include_deleted:
        abort(404)
    return note


def _course(course_id):
    if not course_id:
        return None
    course = db.session.get(Course, course_id)
    if course is None or course.user_id != current_user.id or course.deleted_at is not None:
        return None
    return course


def _folders():
    rows = (
        db.session.query(Note.folder)
        .filter(
            Note.user_id == current_user.id,
            Note.deleted_at.is_(None),
            Note.folder.isnot(None),
            Note.folder != "",
        )
        .distinct()
        .order_by(Note.folder)
        .all()
    )
    return [row[0] for row in rows]


def _payload(form):
    title = form.get("title", "").strip() or "Untitled note"
    content = sanitize_note_html(form.get("content", ""))
    folder = form.get("folder", "").strip()[:80] or None
    course = _course(form.get("course_id", type=int))
    return title[:200], content, folder, course


@notes_bp.route("/")
@login_required
def index():
    query = Note.query.filter_by(user_id=current_user.id, deleted_at=None)

    search = request.args.get("q", "").strip()
    if search:
        needle = f"%{search}%"
        query = query.filter(
            db.or_(Note.title.ilike(needle), Note.content.ilike(needle))
        )

    course_id = request.args.get("course_id", type=int)
    selected_course = _course(course_id) if course_id else None
    if selected_course:
        query = query.filter(Note.course_id == selected_course.id)

    folder = request.args.get("folder", "").strip()
    if folder:
        query = query.filter(Note.folder == folder)

    view = request.args.get("view", "")
    if view == "favorites":
        query = query.filter(Note.favorite.is_(True))
    elif view == "pinned":
        query = query.filter(Note.pinned.is_(True))

    notes = query.order_by(
        Note.pinned.desc(), Note.updated_at.desc(), Note.id.desc()
    ).all()

    recent = (
        Note.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Note.updated_at.desc())
        .limit(5)
        .all()
    )

    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )

    return render_template(
        "sections/notes.html",
        notes=notes,
        recent=recent,
        folders=_folders(),
        courses=courses,
        selected_course=selected_course,
        search=search,
        folder=folder,
        view=view,
    )


@notes_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    folders = _folders()

    if request.method == "POST":
        title, content, folder, course = _payload(request.form)
        note = Note(
            user_id=current_user.id,
            title=title,
            content=content,
            folder=folder,
            course_id=course.id if course else None,
            pinned=request.form.get("pinned") == "on",
            favorite=request.form.get("favorite") == "on",
        )
        db.session.add(note)
        db.session.commit()
        flash("Note saved.", "success")
        if request.form.get("stay") == "on":
            return redirect(url_for("notes.edit", note_id=note.id))
        return redirect(url_for("notes.detail", note_id=note.id))

    return render_template(
        "sections/note_editor.html",
        note=None,
        courses=courses,
        folders=folders,
        default_course=request.args.get("course_id", type=int),
    )


@notes_bp.route("/<int:note_id>")
@login_required
def detail(note_id):
    note = owned_note(note_id)
    return render_template("sections/note_detail.html", note=note)


@notes_bp.route("/<int:note_id>/edit", methods=["GET", "POST"])
@login_required
def edit(note_id):
    note = owned_note(note_id)
    courses = (
        Course.query.filter_by(user_id=current_user.id, deleted_at=None)
        .order_by(Course.code)
        .all()
    )
    folders = _folders()

    if request.method == "POST":
        title, content, folder, course = _payload(request.form)
        note.title = title
        note.content = content
        note.folder = folder
        note.course_id = course.id if course else None
        note.pinned = request.form.get("pinned") == "on"
        note.favorite = request.form.get("favorite") == "on"
        db.session.commit()
        flash("Note updated.", "success")
        return redirect(url_for("notes.detail", note_id=note.id))

    return render_template(
        "sections/note_editor.html",
        note=note,
        courses=courses,
        folders=folders,
        default_course=note.course_id,
    )


@notes_bp.route("/<int:note_id>/autosave", methods=["POST"])
@login_required
def autosave(note_id):
    note = owned_note(note_id)
    payload = request.get_json(silent=True) or {}
    title = (payload.get("title") or "").strip() or "Untitled note"
    note.title = title[:200]
    note.content = sanitize_note_html(payload.get("content", ""))
    db.session.commit()
    return jsonify(
        ok=True,
        updated_at=note.updated_at.strftime("%H:%M:%S"),
        title=note.title,
    )


@notes_bp.route("/<int:note_id>/pin", methods=["POST"])
@login_required
def pin(note_id):
    note = owned_note(note_id)
    note.pinned = not note.pinned
    db.session.commit()
    return redirect(request.form.get("next") or url_for("notes.index"))


@notes_bp.route("/<int:note_id>/favorite", methods=["POST"])
@login_required
def favorite(note_id):
    note = owned_note(note_id)
    note.favorite = not note.favorite
    db.session.commit()
    return redirect(request.form.get("next") or url_for("notes.index"))


@notes_bp.route("/<int:note_id>/delete", methods=["POST"])
@login_required
def delete(note_id):
    note = owned_note(note_id)
    note.deleted_at = utcnow()
    db.session.commit()
    flash("Note moved to Recently Deleted. Its content was preserved.", "info")
    return redirect(url_for("notes.index"))
