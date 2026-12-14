"""Small schema upgrade helper for file-backed SQLite and Postgres.

``db.create_all()`` creates missing tables but never adds columns to a table that
already exists, so new user preferences are added with ``ALTER TABLE``. Existing
rows receive the SQL defaults and keep their data. The column types below are
portable across SQLite and Postgres.
"""

from sqlalchemy import inspect, text

from .extensions import db

USER_COLUMNS = {
    "nickname": "VARCHAR(60)",
    "theme": "VARCHAR(32) NOT NULL DEFAULT 'mono'",
    "alarm_sound": "VARCHAR(32) NOT NULL DEFAULT 'chime'",
    "alarm_volume": "INTEGER NOT NULL DEFAULT 70",
    "alarm_muted": "BOOLEAN NOT NULL DEFAULT FALSE",
    "ambient_sound": "VARCHAR(32) NOT NULL DEFAULT 'none'",
    "ambient_volume": "INTEGER NOT NULL DEFAULT 35",
    "bg_music": "VARCHAR(32) NOT NULL DEFAULT 'none'",
    "bg_music_volume": "INTEGER NOT NULL DEFAULT 40",
    "bg_music_enabled": "BOOLEAN NOT NULL DEFAULT FALSE",
    "weekly_goal_hours": "FLOAT NOT NULL DEFAULT 10",
    "analytics_chart": "VARCHAR(16) NOT NULL DEFAULT 'bar'",
}


TABLE_COLUMNS = {
    "quiz_attempts": {
        "duration_seconds": "INTEGER",
    },
    "courses": {"deleted_at": "TIMESTAMP"},
    "class_schedules": {"deleted_at": "TIMESTAMP"},
    "flashcards": {"deleted_at": "TIMESTAMP"},
    "quizzes": {"deleted_at": "TIMESTAMP"},
    "course_resources": {"deleted_at": "TIMESTAMP"},
}

# Tables that belonged only to the removed Grade Calculator and Exam Practice
# features. They are dropped in child-to-parent order so no foreign keys dangle.
OBSOLETE_TABLES = (
    "practice_exam_attempts",
    "practice_exam_questions",
    "practice_exams",
    "grade_entries",
    "grade_categories",
    "grade_settings",
)


def _add_missing_columns(table: str, columns: dict[str, str], existing: set[str]) -> None:
    for name, ddl in columns.items():
        if name not in existing:
            db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


def upgrade_schema() -> None:
    db.create_all()

    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())

    for table in OBSOLETE_TABLES:
        if table in tables:
            db.session.execute(text(f"DROP TABLE IF EXISTS {table}"))

    if "users" in tables:
        existing = {column["name"] for column in inspector.get_columns("users")}
        _add_missing_columns("users", USER_COLUMNS, existing)

    for table, columns in TABLE_COLUMNS.items():
        if table in tables:
            existing = {column["name"] for column in inspector.get_columns(table)}
            _add_missing_columns(table, columns, existing)

    db.session.commit()
