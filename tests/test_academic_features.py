import unittest
from datetime import date, datetime, time, timedelta

from app.academics import grade_summary
from app import create_app
from app.extensions import db
from app.models import (
    Assessment,
    CalendarEvent,
    Course,
    Flashcard,
    GradeCategory,
    GradeEntry,
    GradeSettings,
    Note,
    PracticeExam,
    PracticeExamAttempt,
    Quiz,
    QuizQuestion,
    StudyGoal,
    StudySession,
    Subtask,
    Task,
    User,
)
from config import TestingConfig


class AcademicFeaturesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()
        self.client.post(
            "/auth/register",
            data={
                "full_name": "Demo Student",
                "email": "demo@index.local",
                "password": "indexdemo123",
                "confirm_password": "indexdemo123",
            },
        )
        self.client.post(
            "/auth/login",
            data={"email": "demo@index.local", "password": "indexdemo123"},
        )

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def user(self):
        with self.app.app_context():
            return User.query.filter_by(email="demo@index.local").first()

    def make_course(self, code="CS 201", name="Data Structures"):
        self.client.post(
            "/courses/new",
            data={"name": name, "code": code, "color": "#1d4ed8"},
        )
        with self.app.app_context():
            return Course.query.filter_by(code=code).first()

    def test_nickname_changes_greeting_not_login_identity(self):
        self.client.post("/settings/profile", data={"nickname": "Dee"})
        with self.app.app_context():
            user = User.query.filter_by(email="demo@index.local").first()
            self.assertEqual(user.nickname, "Dee")
            self.assertEqual(user.full_name, "Demo Student")
            self.assertEqual(user.email, "demo@index.local")
            self.assertEqual(user.greeting_name, "Dee")

        response = self.client.get("/dashboard")
        self.assertIn(b"Welcome back, Dee", response.data)

    def test_profile_settings_has_confirmed_logout_button(self):
        response = self.client.get("/settings/profile")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'action="/auth/logout"', response.data)
        self.assertIn(b'data-confirm="Are you sure you want to log out?"', response.data)
        self.assertIn(b"btn-logout", response.data)
        self.assertIn(b"Log out", response.data)

    def test_subtasks_do_not_change_main_task_status(self):
        self.client.post("/tasks/new", data={"title": "Write essay", "priority": "medium"})
        with self.app.app_context():
            task = Task.query.filter_by(title="Write essay").first()
            task_id = task.id

        self.client.post(f"/tasks/{task_id}/subtasks", data={"title": "Outline"})
        with self.app.app_context():
            subtask = Subtask.query.filter_by(task_id=task_id).first()
            subtask_id = subtask.id

        self.client.post(f"/tasks/{task_id}/subtasks/{subtask_id}/toggle")
        with self.app.app_context():
            subtask = db.session.get(Subtask, subtask_id)
            task = db.session.get(Task, task_id)
            self.assertTrue(subtask.completed)
            self.assertFalse(task.completed)
            self.assertEqual(task.subtask_done, 1)
            self.assertEqual(task.subtask_percent, 100)

        self.client.post(f"/tasks/{task_id}/subtasks/{subtask_id}/toggle")
        with self.app.app_context():
            self.assertFalse(db.session.get(Subtask, subtask_id).completed)

    def test_multi_day_schedule_creates_meetings_and_blocks_overlap(self):
        course = self.make_course()
        self.client.post(
            "/schedule/new",
            data={
                "course_id": course.id,
                "days": ["0", "2"],
                "start_time": "09:00",
                "end_time": "10:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(
                Course.query.filter_by(code="CS 201").first().schedule_entries.__len__(), 2
            )

        other = self.make_course(code="MA 210", name="Discrete Math")
        self.client.post(
            "/schedule/new",
            data={
                "course_id": other.id,
                "days": ["0"],
                "start_time": "09:30",
                "end_time": "10:30",
            },
        )
        with self.app.app_context():
            self.assertEqual(Course.query.filter_by(code="MA 210").first().schedule_entries.__len__(), 0)

        # Back-to-back meetings are allowed.
        self.client.post(
            "/schedule/new",
            data={
                "course_id": other.id,
                "days": ["0"],
                "start_time": "10:00",
                "end_time": "11:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(Course.query.filter_by(code="MA 210").first().schedule_entries.__len__(), 1)

    def test_calendar_combines_class_task_and_assessment_events(self):
        course = self.make_course()
        target = date.today()
        self.client.post(
            "/schedule/new",
            data={
                "course_id": course.id,
                "days": [str(target.weekday())],
                "start_time": "09:00",
                "end_time": "10:00",
            },
        )
        due = datetime.combine(target, time(17, 0)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(
            "/assignments/new",
            data={
                "title": "Final project",
                "category": "project",
                "priority": "high",
                "status": "not_started",
                "due_at": due,
                "course_id": course.id,
            },
        )
        response = self.client.get(f"/calendar/?view=day&date={target.isoformat()}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Final project", response.data)
        self.assertIn(course.code.encode(), response.data)
        from app.routes.calendar import _events_between

        with self.app.test_request_context("/calendar/"):
            events = _events_between(self.user().id, target, target)
        project_events = [event for event in events if event["title"] == "Final project"]
        self.assertEqual(len(project_events), 1, "linked events must not duplicate")

    def test_note_sanitizes_and_restores_from_trash(self):
        self.client.post(
            "/notes/new",
            data={
                "title": "Lecture",
                "content": "<h2>Title</h2><script>alert(1)</script><p>Body</p>",
            },
        )
        with self.app.app_context():
            note = Note.query.filter_by(title="Lecture").first()
            note_id = note.id
            self.assertNotIn("<script", note.content)
            self.assertIn("<h2>Title</h2>", note.content)

        response = self.client.post(f"/notes/{note_id}/autosave", json={"title": "Lecture 2", "content": "<p>Updated</p>"})
        self.assertEqual(response.status_code, 200)

        self.client.post(f"/notes/{note_id}/delete")
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Note, note_id).deleted_at)

        self.client.post(f"/recently-deleted/note/{note_id}/restore")
        with self.app.app_context():
            note = db.session.get(Note, note_id)
            self.assertIsNone(note.deleted_at)
            self.assertEqual(note.title, "Lecture 2")

    def test_daily_goal_progress_from_completed_session(self):
        user = self.user()
        today = date.today()
        with self.app.app_context():
            db.session.add(
                StudySession(
                    user_id=user.id,
                    duration_minutes=45,
                    started_at=datetime.combine(today, time(9, 0)),
                    completed_at=datetime.combine(today, time(9, 45)),
                    source="timer",
                )
            )
            db.session.add(
                StudyGoal(
                    user_id=user.id,
                    goal_date=today,
                    kind="study_minutes",
                    target=60,
                )
            )
            db.session.commit()

        response = self.client.get(f"/goals/?date={today.isoformat()}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"45 / 60", response.data)
        self.assertIn(b"15 min remaining", response.data)

    def test_practice_exam_copies_questions_and_keeps_original_quiz(self):
        course = self.make_course()
        with self.app.app_context():
            quiz = Quiz(course_id=course.id, title="Original quiz")
            db.session.add(quiz)
            db.session.flush()
            db.session.add(
                QuizQuestion(
                    quiz_id=quiz.id,
                    position=0,
                    prompt="2 + 2?",
                    options=["3", "4", "5", "6"],
                    correct_index=1,
                )
            )
            db.session.commit()
            quiz_id = quiz.id

        self.client.post(
            "/practice/new",
            data={
                "title": "Practice midterm",
                "question_order": "sequential",
                "quiz_ids": [str(quiz_id)],
            },
        )
        with self.app.app_context():
            exam = PracticeExam.query.filter_by(title="Practice midterm").first()
            self.assertIsNotNone(exam)
            self.assertEqual(len(exam.questions), 1)
            exam_id = exam.id
            original = db.session.get(Quiz, quiz_id)
            self.assertIsNotNone(original)
            self.assertEqual(len(original.questions), 1)

        self.client.post(f"/practice/{exam_id}/submit", data={"duration_seconds": "30"})
        with self.app.app_context():
            attempt = PracticeExamAttempt.query.filter_by(exam_id=exam_id).first()
            self.assertEqual(attempt.score, 0)
            self.assertEqual(attempt.total, 1)

    def test_grade_calculator_weighted_and_missing(self):
        course = self.make_course()
        with self.app.app_context():
            settings = GradeSettings(user_id=self.user().id, course_id=course.id, method="weighted")
            db.session.add(settings)
            db.session.flush()
            exams = GradeCategory(settings_id=settings.id, name="Exams", weight=60)
            homework = GradeCategory(settings_id=settings.id, name="Homework", weight=40)
            db.session.add_all([exams, homework])
            db.session.flush()
            db.session.add_all(
                [
                    GradeEntry(settings_id=settings.id, category_id=exams.id, name="Midterm", score=80, total=100),
                    GradeEntry(settings_id=settings.id, category_id=homework.id, name="HW 1", score=9, total=10),
                    GradeEntry(settings_id=settings.id, category_id=homework.id, name="HW 2", score=None, total=10),
                ]
            )
            db.session.commit()
            summary = grade_summary(settings)
            self.assertAlmostEqual(summary.current, 84.0)
            self.assertEqual(len(summary.missing), 1)
            self.assertEqual(summary.missing[0].name, "HW 2")

    def test_grade_calculator_entry_weights_and_points_method(self):
        course = self.make_course()
        with self.app.app_context():
            settings = GradeSettings(
                user_id=self.user().id, course_id=course.id, method="weighted"
            )
            db.session.add(settings)
            db.session.flush()
            db.session.add_all(
                [
                    GradeEntry(settings_id=settings.id, name="Essay", score=80, total=100, weight=70),
                    GradeEntry(settings_id=settings.id, name="Presentation", score=90, total=100, weight=30),
                ]
            )
            db.session.commit()
            summary = grade_summary(settings)
            self.assertAlmostEqual(summary.current, 83.0)
            self.assertEqual(len(summary.entry_weighted), 2)

            settings.method = "points"
            db.session.commit()
            summary = grade_summary(settings)
            self.assertAlmostEqual(summary.current, 85.0)

    def test_course_purge_detaches_new_records(self):
        course = self.make_course()
        today = date.today()
        with self.app.app_context():
            user = User.query.filter_by(email="demo@index.local").first()
            db.session.add(Note(user_id=user.id, course_id=course.id, title="Kept note"))
            db.session.add(
                Assessment(user_id=user.id, course_id=course.id, title="Kept assessment")
            )
            db.session.add(
                CalendarEvent(
                    user_id=user.id,
                    course_id=course.id,
                    title="Kept event",
                    start_at=datetime.combine(today, time(9, 0)),
                )
            )
            db.session.flush()
            course = db.session.get(Course, course.id)
            course.deleted_at = datetime.utcnow()
            db.session.commit()
            course_id = course.id

        self.client.post(f"/recently-deleted/course/{course_id}/purge")
        with self.app.app_context():
            self.assertIsNone(Note.query.filter_by(title="Kept note").first().course_id)
            self.assertIsNone(
                Assessment.query.filter_by(title="Kept assessment").first().course_id
            )
            self.assertIsNone(
                CalendarEvent.query.filter_by(title="Kept event").first().course_id
            )

    def test_assignment_completion_updates_linked_task_without_calendar_duplicate(self):
        course = self.make_course()
        due = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(
            "/assignments/new",
            data={
                "title": "Essay draft",
                "category": "assignment",
                "priority": "high",
                "status": "not_started",
                "due_at": due,
                "course_id": course.id,
                "create_task": "on",
            },
        )
        with self.app.app_context():
            assessment = Assessment.query.filter_by(title="Essay draft").first()
            self.assertIsNotNone(assessment.task_id)
            assessment_id = assessment.id
            task_id = assessment.task_id

        self.client.post(
            f"/assignments/{assessment_id}/status",
            data={"status": "completed"},
        )
        with self.app.app_context():
            self.assertTrue(db.session.get(Task, task_id).completed)

        response = self.client.get("/calendar/")
        self.assertEqual(response.status_code, 200)

        from app.routes.calendar import _events_between

        with self.app.test_request_context("/calendar/"):
            events = _events_between(
                self.user().id, due_date := datetime.strptime(due, "%Y-%m-%dT%H:%M").date(),
                due_date,
            )
        self.assertEqual(
            len([event for event in events if event["title"] == "Essay draft"]),
            1,
            "linked task must not duplicate the assessment event",
        )


if __name__ == "__main__":
    unittest.main()
