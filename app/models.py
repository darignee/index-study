from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    # Identity
    nickname = db.Column(db.String(60))

    # Appearance
    theme = db.Column(db.String(32), nullable=False, default="mono")

    # Audio preferences
    alarm_sound = db.Column(db.String(32), nullable=False, default="chime")
    alarm_volume = db.Column(db.Integer, nullable=False, default=70)
    alarm_muted = db.Column(db.Boolean, nullable=False, default=False)
    ambient_sound = db.Column(db.String(32), nullable=False, default="none")
    ambient_volume = db.Column(db.Integer, nullable=False, default=35)
    bg_music = db.Column(db.String(32), nullable=False, default="none")
    bg_music_volume = db.Column(db.Integer, nullable=False, default=40)
    bg_music_enabled = db.Column(db.Boolean, nullable=False, default=False)

    # Goals
    weekly_goal_hours = db.Column(db.Float, nullable=False, default=10.0)

    # Analytics preference
    analytics_chart = db.Column(db.String(16), nullable=False, default="bar")

    courses = db.relationship(
        "Course", back_populates="owner", cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def initials(self) -> str:
        parts = self.full_name.split()
        if not parts:
            return "?"
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    @property
    def greeting_name(self) -> str:
        """Nickname if set, otherwise the student's account first name."""
        nickname = (self.nickname or "").strip()
        if nickname:
            return nickname
        parts = self.full_name.split()
        return parts[0] if parts else "Student"

    @property
    def display_name(self) -> str:
        nickname = (self.nickname or "").strip()
        return nickname or self.full_name

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.email}>"


class Course(db.Model):
    __tablename__ = "courses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(30), nullable=False)
    color = db.Column(db.String(16), nullable=False, default="#52525b")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    owner = db.relationship("User", back_populates="courses")
    resources = db.relationship(
        "CourseResource",
        back_populates="course",
        cascade="all, delete-orphan",
        order_by="CourseResource.created_at",
    )
    schedule_entries = db.relationship(
        "ClassSchedule", back_populates="course", cascade="all, delete-orphan"
    )
    flashcards = db.relationship(
        "Flashcard", back_populates="course", cascade="all, delete-orphan"
    )
    quizzes = db.relationship(
        "Quiz", back_populates="course", cascade="all, delete-orphan"
    )
    notes = db.relationship("Note", back_populates="course")
    assessments = db.relationship("Assessment", back_populates="course")
    practice_exams = db.relationship("PracticeExam", back_populates="course")
    grade_settings = db.relationship(
        "GradeSettings",
        back_populates="course",
        cascade="all, delete-orphan",
        uselist=False,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Course {self.code}>"


class CourseResource(db.Model):
    __tablename__ = "course_resources"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id"), nullable=False, index=True
    )
    title = db.Column(db.String(160), nullable=False)
    kind = db.Column(db.String(16), nullable=False, default="link")  # link | file
    link_url = db.Column(db.String(1000))
    file_name = db.Column(db.String(255))
    stored_name = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="resources")


class ClassSchedule(db.Model):
    __tablename__ = "class_schedules"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id"), nullable=False, index=True
    )
    day_of_week = db.Column(db.Integer, nullable=False)  # 0 = Monday
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    instructor = db.Column(db.String(120))
    room = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="schedule_entries")


class Task(db.Model):
    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    deadline = db.Column(db.DateTime)
    priority = db.Column(db.String(10), nullable=False, default="medium")
    completed = db.Column(db.Boolean, nullable=False, default=False)
    completed_at = db.Column(db.DateTime)
    deleted_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    course = db.relationship("Course")
    subtasks = db.relationship(
        "Subtask",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Subtask.position, Subtask.id",
    )

    @property
    def subtask_done(self) -> int:
        return sum(1 for subtask in self.subtasks if subtask.completed)

    @property
    def subtask_total(self) -> int:
        return len(self.subtasks)

    @property
    def subtask_percent(self) -> int:
        total = self.subtask_total
        return round(self.subtask_done / total * 100) if total else 0


class StudySession(db.Model):
    __tablename__ = "study_sessions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    duration_minutes = db.Column(db.Integer, nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    completed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    source = db.Column(db.String(16), nullable=False, default="timer")

    course = db.relationship("Course")


class Flashcard(db.Model):
    __tablename__ = "flashcards"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id"), nullable=False, index=True
    )
    front = db.Column(db.Text, nullable=False)
    back = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="flashcards")


class Quiz(db.Model):
    __tablename__ = "quizzes"

    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(
        db.Integer, db.ForeignKey("courses.id"), nullable=False, index=True
    )
    title = db.Column(db.String(160), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="quizzes")
    questions = db.relationship(
        "QuizQuestion",
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="QuizQuestion.position",
    )
    attempts = db.relationship(
        "QuizAttempt",
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="QuizAttempt.completed_at.desc()",
    )


class QuizQuestion(db.Model):
    __tablename__ = "quiz_questions"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False, index=True)
    position = db.Column(db.Integer, nullable=False, default=0)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct_index = db.Column(db.Integer, nullable=False)

    quiz = db.relationship("Quiz", back_populates="questions")


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"

    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    answers = db.Column(db.JSON)
    duration_seconds = db.Column(db.Integer)
    completed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    quiz = db.relationship("Quiz", back_populates="attempts")


class Subtask(db.Model):
    __tablename__ = "subtasks"

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    completed = db.Column(db.Boolean, nullable=False, default=False)
    completed_at = db.Column(db.DateTime)
    position = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    task = db.relationship("Task", back_populates="subtasks")


class CalendarEvent(db.Model):
    __tablename__ = "calendar_events"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(24), nullable=False, default="personal")
    start_at = db.Column(db.DateTime, nullable=False, index=True)
    end_at = db.Column(db.DateTime)
    all_day = db.Column(db.Boolean, nullable=False, default=False)
    reminder_minutes = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    course = db.relationship("Course")


class Assessment(db.Model):
    __tablename__ = "assessments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(24), nullable=False, default="assignment")
    due_at = db.Column(db.DateTime, index=True)
    priority = db.Column(db.String(10), nullable=False, default="medium")
    status = db.Column(db.String(20), nullable=False, default="not_started")
    link_url = db.Column(db.String(1000))
    reminder_minutes = db.Column(db.Integer, nullable=False, default=0)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), index=True)
    completed_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="assessments")
    task = db.relationship("Task")


class Note(db.Model):
    __tablename__ = "notes"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    title = db.Column(db.String(200), nullable=False, default="Untitled note")
    content = db.Column(db.Text, nullable=False, default="")
    folder = db.Column(db.String(80))
    pinned = db.Column(db.Boolean, nullable=False, default=False)
    favorite = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="notes")


class FlashcardReview(db.Model):
    __tablename__ = "flashcard_reviews"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    flashcard_id = db.Column(
        db.Integer, db.ForeignKey("flashcards.id"), nullable=False, index=True
    )
    reviewed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    flashcard = db.relationship("Flashcard")


class StudyGoal(db.Model):
    __tablename__ = "study_goals"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    goal_date = db.Column(db.Date, nullable=False, index=True)
    kind = db.Column(db.String(24), nullable=False, default="study_minutes")
    target = db.Column(db.Float, nullable=False, default=60)
    assessment_id = db.Column(db.Integer, db.ForeignKey("assessments.id"), index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    assessment = db.relationship("Assessment")


class PracticeExam(db.Model):
    __tablename__ = "practice_exams"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), index=True)
    title = db.Column(db.String(160), nullable=False)
    time_limit_minutes = db.Column(db.Integer)
    passing_percent = db.Column(db.Integer)
    question_order = db.Column(db.String(16), nullable=False, default="sequential")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    deleted_at = db.Column(db.DateTime, index=True)

    course = db.relationship("Course", back_populates="practice_exams")
    questions = db.relationship(
        "PracticeExamQuestion",
        back_populates="exam",
        cascade="all, delete-orphan",
        order_by="PracticeExamQuestion.position",
    )
    attempts = db.relationship(
        "PracticeExamAttempt",
        back_populates="exam",
        cascade="all, delete-orphan",
        order_by="PracticeExamAttempt.completed_at.desc()",
    )


class PracticeExamQuestion(db.Model):
    __tablename__ = "practice_exam_questions"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(
        db.Integer, db.ForeignKey("practice_exams.id"), nullable=False, index=True
    )
    position = db.Column(db.Integer, nullable=False, default=0)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct_index = db.Column(db.Integer, nullable=False)
    explanation = db.Column(db.Text)
    source_quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"))
    source_question_id = db.Column(db.Integer, db.ForeignKey("quiz_questions.id"))

    exam = db.relationship("PracticeExam", back_populates="questions")


class PracticeExamAttempt(db.Model):
    __tablename__ = "practice_exam_attempts"

    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(
        db.Integer, db.ForeignKey("practice_exams.id"), nullable=False, index=True
    )
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    answers = db.Column(db.JSON)
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    duration_seconds = db.Column(db.Integer)

    exam = db.relationship("PracticeExam", back_populates="attempts")


class GradeSettings(db.Model):
    __tablename__ = "grade_settings"
    __table_args__ = (
        db.UniqueConstraint("user_id", "course_id", name="uq_grade_user_course"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False, index=True)
    method = db.Column(db.String(16), nullable=False, default="weighted")
    target_grade = db.Column(db.Float)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    course = db.relationship("Course", back_populates="grade_settings")
    categories = db.relationship(
        "GradeCategory",
        back_populates="settings",
        cascade="all, delete-orphan",
        order_by="GradeCategory.position, GradeCategory.id",
    )
    entries = db.relationship(
        "GradeEntry",
        back_populates="settings",
        cascade="all, delete-orphan",
        order_by="GradeEntry.assessment_date, GradeEntry.id",
    )


class GradeCategory(db.Model):
    __tablename__ = "grade_categories"

    id = db.Column(db.Integer, primary_key=True)
    settings_id = db.Column(
        db.Integer, db.ForeignKey("grade_settings.id"), nullable=False, index=True
    )
    name = db.Column(db.String(60), nullable=False)
    weight = db.Column(db.Float, nullable=False, default=0)
    position = db.Column(db.Integer, nullable=False, default=0)

    settings = db.relationship("GradeSettings", back_populates="categories")


class GradeEntry(db.Model):
    __tablename__ = "grade_entries"

    id = db.Column(db.Integer, primary_key=True)
    settings_id = db.Column(
        db.Integer, db.ForeignKey("grade_settings.id"), nullable=False, index=True
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("grade_categories.id"), index=True
    )
    name = db.Column(db.String(160), nullable=False)
    score = db.Column(db.Float)
    total = db.Column(db.Float)
    weight = db.Column(db.Float)
    assessment_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    settings = db.relationship("GradeSettings", back_populates="entries")
    category = db.relationship("GradeCategory")
