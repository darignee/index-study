from flask import Blueprint, render_template
from flask_login import current_user, login_required

from ..models import Course, Task
from ..services import sort_tasks, study_overview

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
    return render_template(
        "sections/focus.html",
        courses=courses,
        tasks=tasks,
        overview=study_overview(current_user.id),
    )
