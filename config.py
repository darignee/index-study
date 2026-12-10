import os


class Config:
    """Base configuration used by the app factory."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")

    # Flask-SQLAlchemy resolves relative SQLite paths against the instance folder.
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///studysync.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Session hardening.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True

    # CSRF protection is on by default; the test config disables it.
    CSRF_ENABLED = True

    # Course material uploads.
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    CSRF_ENABLED = False
    SECRET_KEY = "testing-secret"
