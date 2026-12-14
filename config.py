import os


def database_uri() -> str:
    """Return the SQLAlchemy URI, accepting Render's ``postgres://`` alias."""
    uri = os.environ.get("DATABASE_URL", "sqlite:///studysync.db")
    if uri.startswith("postgres://"):
        uri = "postgresql://" + uri[len("postgres://"):]
    return uri


class Config:
    """Base configuration used by the app factory."""

    # Render generates a strong value for this variable. The fallback is only
    # for local development and must never be used for a public deployment.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-secret-change-me")

    # Flask-SQLAlchemy resolves relative SQLite paths against the instance folder.
    SQLALCHEMY_DATABASE_URI = database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Persistent uploads live outside the app bundle on Render.
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or None

    # Session hardening. Render serves the app over HTTPS, so production sets
    # SESSION_COOKIE_SECURE=1.
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE

    # CSRF protection is on by default; the test config disables it.
    CSRF_ENABLED = True

    # Course material uploads.
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    CSRF_ENABLED = False
    SECRET_KEY = "testing-secret"
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False
