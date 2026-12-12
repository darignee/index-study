"""Small schema upgrade helper for the existing SQLite database.

``db.create_all()`` creates missing tables but never adds columns to a table that
already exists, so new user preferences are added with ``ALTER TABLE``. Existing
rows receive the SQL defaults and keep their data.
"""

from sqlalchemy import inspect, text

from .extensions import db

USER_COLUMNS = {
    "nickname": "VARCHAR(60)",
    "theme": "VARCHAR(32) NOT NULL DEFAULT 'mono'",
    "alarm_sound": "VARCHAR(32) NOT NULL DEFAULT 'chime'",
    "alarm_volume": "INTEGER NOT NULL DEFAULT 70",
    "alarm_muted": "BOOLEAN NOT NULL DEFAULT 0",
    "ambient_sound": "VARCHAR(32) NOT NULL DEFAULT 'none'",
    "ambient_volume": "INTEGER NOT NULL DEFAULT 35",
    "bg_music": "VARCHAR(32) NOT NULL DEFAULT 'none'",
    "bg_music_volume": "INTEGER NOT NULL DEFAULT 40",
    "bg_music_enabled": "BOOLEAN NOT NULL DEFAULT 0",
    "weekly_goal_hours": "FLOAT NOT NULL DEFAULT 10",
    "analytics_chart": "VARCHAR(16) NOT NULL DEFAULT 'bar'",
}


TABLE_COLUMNS = {
    "quiz_attempts": {
        "duration_seconds": "INTEGER",
    },
    "courses": {"deleted_at": "DATETIME"},
    "class_schedules": {"deleted_at": "DATETIME"},
    "flashcards": {"deleted_at": "DATETIME"},
    "quizzes": {"deleted_at": "DATETIME"},
    "course_resources": {"deleted_at": "DATETIME"},
    "grade_entries": {"weight": "FLOAT"},
}


def _add_missing_columns(table: str, columns: dict[str, str], existing: set[str]) -> None:
    for name, ddl in columns.items():
        if name not in existing:
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def upgrade_schema() -> None:
    db.create_all()

    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())

    if "users" in tables:
        existing = {column["name"] for column in inspector.get_columns("users")}
        _add_missing_columns("users", USER_COLUMNS, existing)

    for table, columns in TABLE_COLUMNS.items():
        if table in tables:
            existing = {column["name"] for column in inspector.get_columns(table)}
            _add_missing_columns(table, columns, existing)

    db.session.commit()
