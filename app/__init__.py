import os

from flask import Flask, render_template, request
from flask_login import current_user
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config

from .extensions import db, login_manager
from .schema import upgrade_schema
from .security import csrf_token, validate_csrf


def _ensure_runtime_directories(app: Flask) -> None:
    """Create the parent folder for a file-backed SQLite DB and uploads."""
    uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if uri.startswith("sqlite:///"):
        path = uri[len("sqlite:///"):]
        if path and path != ":memory:":
            if not os.path.isabs(path):
                path = os.path.join(app.instance_path, path)
            os.makedirs(os.path.dirname(path), exist_ok=True)

    upload_folder = app.config.get("UPLOAD_FOLDER")
    if upload_folder:
        os.makedirs(upload_folder, exist_ok=True)


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_class)

    # Render terminates TLS at its proxy and forwards the original scheme/host.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_port=1)

    _ensure_runtime_directories(app)

    db.init_app(app)
    login_manager.init_app(app)

    # Importing the models registers them with SQLAlchemy before create_all().
    from .models import User  # noqa: F401

    @login_manager.user_loader
    def load_user(user_id: str):
        return db.session.get(User, int(user_id)) if user_id.isdigit() else None

    @app.before_request
    def _protect_against_csrf():
        if app.config.get("CSRF_ENABLED", True) and request.method == "POST":
            validate_csrf()

    app.jinja_env.globals["csrf_token"] = csrf_token

    # Friendly pages for the errors a student can actually reach: a bad link, a
    # record that belongs to someone else, an oversized upload, a failed write.
    from werkzeug.exceptions import HTTPException

    error_copy = {
        400: ("Bad request", "The request could not be processed. Please try again."),
        404: (
            "Page not found",
            "This page does not exist, or the record belongs to another account.",
        ),
        405: ("Method not allowed", "That action is not available on this page."),
        413: ("File too large", "Course materials must be 16 MB or smaller."),
        500: (
            "Something went wrong",
            "The request could not be completed, so nothing was saved.",
        ),
    }

    @app.errorhandler(HTTPException)
    def _handle_http_error(error):
        code = error.code or 500
        if code >= 500:
            db.session.rollback()
        title, message = error_copy.get(code, ("Something went wrong", "Please try again."))
        if code == 400 and "csrf" in str(error.description or "").lower():
            message = "Your session expired. Reload the page and try again."
        return (
            render_template("errors/error.html", code=code, title=title, message=message),
            code,
        )

    from .academics import (
        ASSESSMENT_CATEGORIES,
        ASSESSMENT_STATUSES,
        TASK_KINDS,
        EVENT_CATEGORIES,
        GOAL_KINDS,
        format_countdown,
    )
    from .appearance import (
        ALARMS,
        CHART_TYPES,
        COURSE_COLORS,
        THEMES,
    )
    from .services import DAY_NAMES, format_minutes, format_until, trash_count

    @app.context_processor
    def inject_globals():
        return {
            "THEMES": THEMES,
            "ALARMS": ALARMS,
            "COURSE_COLORS": COURSE_COLORS,
            "CHART_TYPES": CHART_TYPES,
            "DAY_NAMES": DAY_NAMES,
            "ASSESSMENT_CATEGORIES": ASSESSMENT_CATEGORIES,
            "ASSESSMENT_STATUSES": ASSESSMENT_STATUSES,
            "TASK_KINDS": TASK_KINDS,
            "EVENT_CATEGORIES": EVENT_CATEGORIES,
            "GOAL_KINDS": GOAL_KINDS,
            "format_minutes": format_minutes,
            "format_until": format_until,
            "format_countdown": format_countdown,
            "trash_count": trash_count(current_user.id)
            if current_user.is_authenticated
            else 0,
        }

    from .routes.analytics import analytics_bp
    from .routes.auth import auth_bp
    from .routes.calendar import calendar_bp
    from .routes.courses import courses_bp
    from .routes.flashcards import quizzes_bp
    from .routes.focus import focus_bp
    from .routes.goals import goals_bp
    from .routes.main import main_bp
    from .routes.notes import notes_bp
    from .routes.schedule import schedule_bp
    from .routes.settings import settings_bp
    from .routes.tasks import tasks_bp
    from .routes.trash import trash_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(schedule_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(notes_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(focus_bp)
    app.register_blueprint(quizzes_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(trash_bp)

    with app.app_context():
        upgrade_schema()

    return app
