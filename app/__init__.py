from flask import Flask, request

from config import Config

from .extensions import db, login_manager
from .schema import upgrade_schema
from .security import csrf_token, validate_csrf


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__, instance_relative_config=False)
    app.config.from_object(config_class)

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

    from .appearance import ALARMS, AMBIENTS, COURSE_COLORS, THEMES
    from .services import DAY_NAMES, format_minutes, format_until

    @app.context_processor
    def inject_globals():
        return {
            "THEMES": THEMES,
            "ALARMS": ALARMS,
            "AMBIENTS": AMBIENTS,
            "COURSE_COLORS": COURSE_COLORS,
            "DAY_NAMES": DAY_NAMES,
            "format_minutes": format_minutes,
            "format_until": format_until,
        }

    from .routes.analytics import analytics_bp
    from .routes.auth import auth_bp
    from .routes.courses import courses_bp
    from .routes.flashcards import quizzes_bp
    from .routes.main import main_bp
    from .routes.schedule import schedule_bp
    from .routes.settings import settings_bp
    from .routes.tasks import tasks_bp
    from .routes.timer import timer_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(courses_bp)
    app.register_blueprint(schedule_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(timer_bp)
    app.register_blueprint(quizzes_bp)
    app.register_blueprint(analytics_bp)

    with app.app_context():
        upgrade_schema()

    return app
