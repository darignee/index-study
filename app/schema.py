"""Small schema upgrade helper for file-backed SQLite and Postgres.

``db.create_all()`` creates missing tables but never adds columns to a table that
already exists, so new user preferences are added with ``ALTER TABLE``. Existing
rows receive the SQL defaults and keep their data. The column types below are
portable across SQLite and Postgres.
"""

from datetime import date, datetime, time

from sqlalchemy import inspect, text

from .extensions import db

USER_COLUMNS = {
    "nickname": "VARCHAR(60)",
    "theme": "VARCHAR(32) NOT NULL DEFAULT 'mono'",
    "alarm_sound": "VARCHAR(32) NOT NULL DEFAULT 'chime'",
    "alarm_volume": "INTEGER NOT NULL DEFAULT 70",
    "alarm_muted": "BOOLEAN NOT NULL DEFAULT FALSE",
    "weekly_goal_hours": "FLOAT NOT NULL DEFAULT 10",
    "analytics_chart": "VARCHAR(16) NOT NULL DEFAULT 'bar'",
}


TABLE_COLUMNS = {
    "quiz_attempts": {
        "duration_seconds": "INTEGER",
    },
    # A task now carries the old assessment fields, so both features share one
    # table and one page.
    "tasks": {
        "kind": "VARCHAR(24) NOT NULL DEFAULT 'task'",
        "status": "VARCHAR(20) NOT NULL DEFAULT 'not_started'",
        "link_url": "VARCHAR(1000)",
        "reminder_minutes": "INTEGER NOT NULL DEFAULT 0",
    },
    "study_goals": {"task_id": "INTEGER"},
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


def _as_datetime(value):
    """Read a timestamp that came back from a raw SQL query.

    ``SELECT *`` bypasses SQLAlchemy's DateTime type, so SQLite hands the
    values back as strings. Accept both typed and string values.
    """

    if value is None or isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    text_value = str(value).strip().replace("T", " ")
    if not text_value:
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(text_value, fmt)
        except ValueError:
            continue
    return None


def _merge_assessments_into_tasks() -> None:
    """Move old assessment rows into tasks, then retire the old table.

    The merge runs once: as soon as the assessments table is gone the function
    returns. Linked tasks keep their id, so goals and calendar entries that
    pointed at the requirement still point at the same record.
    """

    inspector = inspect(db.engine)
    if "assessments" not in inspector.get_table_names():
        return
    if "tasks" not in inspector.get_table_names():
        return

    from .models import Task

    columns = {column["name"] for column in inspector.get_columns("assessments")}
    if "due_at" not in columns:
        return

    rows = db.session.execute(text("SELECT * FROM assessments")).mappings().all()
    mapping: dict[int, int] = {}

    for row in rows:
        task = None
        if row.get("task_id"):
            task = db.session.get(Task, row["task_id"])

        if task is None:
            task = Task(user_id=row["user_id"])
            db.session.add(task)

        task.course_id = row.get("course_id")
        task.title = row.get("title") or "Untitled requirement"
        task.description = row.get("description")
        task.deadline = _as_datetime(row.get("due_at"))
        task.priority = row.get("priority") or "medium"
        task.kind = row.get("category") or "assignment"
        task.status = row.get("status") or "not_started"
        task.link_url = row.get("link_url")
        task.reminder_minutes = row.get("reminder_minutes") or 0
        task.completed = task.status == "completed"
        task.completed_at = _as_datetime(row.get("completed_at"))
        task.deleted_at = _as_datetime(row.get("deleted_at"))
        created_at = _as_datetime(row.get("created_at"))
        if created_at:
            task.created_at = created_at
        db.session.flush()
        mapping[row["id"]] = task.id

    goal_tables = set(inspector.get_table_names())
    if "study_goals" in goal_tables:
        goal_columns = {
            column["name"] for column in inspector.get_columns("study_goals")
        }
        if "assessment_id" in goal_columns:
            if mapping and "task_id" in goal_columns:
                for assessment_id, task_id in mapping.items():
                    db.session.execute(
                        text(
                            "UPDATE study_goals SET task_id = :task_id "
                            "WHERE assessment_id = :assessment_id"
                        ),
                        {"task_id": task_id, "assessment_id": assessment_id},
                    )
            # The old foreign key must not point at a table that is about to
            # disappear. SQLite ignores FKs unless the pragma is enabled, but
            # the value is meaningless after the merge on any database.
            db.session.execute(text("UPDATE study_goals SET assessment_id = NULL"))
            if db.engine.dialect.name == "postgresql":
                db.session.execute(
                    text(
                        "ALTER TABLE study_goals "
                        "DROP COLUMN IF EXISTS assessment_id"
                    )
                )
    db.session.execute(text("DROP TABLE IF EXISTS assessments"))
    db.session.commit()


def _sync_task_statuses() -> None:
    """Make the status field agree with the completed checkbox.

    Existing tasks predate the merged status field, so their status is the SQL
    default. The checkbox is the historical source of truth; align the label
    once so the status menu does not say "Not started" for a finished task.
    """

    inspector = inspect(db.engine)
    if "tasks" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("tasks")}
    if "status" not in columns:
        return

    from .models import Task

    Task.query.filter(
        Task.completed.is_(True), Task.status != "completed"
    ).update({"status": "completed"}, synchronize_session=False)
    Task.query.filter(
        Task.completed.is_(False), Task.status == "completed"
    ).update({"status": "not_started"}, synchronize_session=False)
    db.session.commit()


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
    _merge_assessments_into_tasks()
    _sync_task_statuses()
