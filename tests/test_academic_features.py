import unittest
from datetime import date, datetime, time, timedelta

from app import create_app
from app.extensions import db
from app.models import (
    Assessment,
    CalendarEvent,
    Course,
    Flashcard,
    Note,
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

    def test_removed_features_are_gone_while_quizzes_and_flashcards_remain(self):
        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertNotIn(b"Grade Calculator", dashboard.data)
        self.assertNotIn(b"Exam Practice", dashboard.data)
        self.assertIn(b"Quizzes", dashboard.data)

        for path in ("/grades/", "/practice/"):
            self.assertEqual(self.client.get(path).status_code, 404, path)
            self.assertEqual(self.client.post(path).status_code, 404, path)

        course = self.make_course()
        self.client.post(
            "/quizzes/flashcards/new",
            data={"course_id": course.id, "front": "Stack order", "back": "LIFO"},
        )
        with self.app.app_context():
            self.assertIsNotNone(Flashcard.query.filter_by(front="Stack order").first())
        flashcards = self.client.get(f"/quizzes/flashcards?course_id={course.id}")
        self.assertIn(b"Stack order", flashcards.data)

        self.client.post(
            "/quizzes/new",
            data={
                "course_id": course.id,
                "title": "Remaining quiz",
                "q_prompt": ["Which structure is FIFO?"],
                "q_option_a": ["Queue"],
                "q_option_b": ["Stack"],
                "q_option_c": ["Tree"],
                "q_option_d": ["Heap"],
                "q_correct": ["0"],
            },
        )
        with self.app.app_context():
            quiz = Quiz.query.filter_by(title="Remaining quiz").first()
            self.assertIsNotNone(quiz)
            quiz_id = quiz.id
            question_id = QuizQuestion.query.filter_by(quiz_id=quiz.id).one().id

        submit = self.client.post(
            f"/quizzes/{quiz_id}/submit", data={f"q_{question_id}": "0"}
        )
        self.assertEqual(submit.status_code, 302)
        history = self.client.get("/quizzes/attempts")
        self.assertIn(b"Remaining quiz", history.data)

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
