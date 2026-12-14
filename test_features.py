import io
import unittest
from datetime import date, datetime, time, timedelta

from app import create_app
from app.extensions import db
from app.models import (
    ClassSchedule,
    Course,
    CourseResource,
    Flashcard,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudySession,
    Task,
    User,
)
from app.services import (
    current_streak,
    format_minutes,
    longest_streak,
    pending_task_count,
    week_start_for,
    weekly_analytics,
)
from config import TestingConfig


class FeatureTestCase(unittest.TestCase):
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

    # ---------- helpers ----------

    def make_course(self, name="Data Structures", code="CS 201"):
        self.client.post(
            "/courses/new",
            data={"name": name, "code": code, "color": "#1d4ed8"},
        )
        with self.app.app_context():
            return Course.query.filter_by(code=code).first().id

    def make_task(self, title="Finish problem set", priority="medium", **extra):
        data = {"title": title, "priority": priority, "description": ""}
        data.update(extra)
        self.client.post("/tasks/new", data=data)
        with self.app.app_context():
            return Task.query.filter_by(title=title).first().id

    def add_session(self, user_id, day, minutes, course_id=None):
        with self.app.app_context():
            db.session.add(
                StudySession(
                    user_id=user_id,
                    course_id=course_id,
                    duration_minutes=minutes,
                    started_at=datetime.combine(day, time(9, 0)),
                    completed_at=datetime.combine(day, time(12, 0)),
                    source="timer",
                )
            )
            db.session.commit()

    def user_id(self):
        with self.app.app_context():
            return User.query.filter_by(email="demo@index.local").first().id

    # ---------- courses ----------

    def test_course_crud_and_detail_page(self):
        course_id = self.make_course()

        response = self.client.get(f"/courses/{course_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Data Structures", response.data)
        self.assertIn(b"CS 201", response.data)

        response = self.client.post(
            f"/courses/{course_id}/edit",
            data={"name": "Algorithms", "code": "CS 301", "color": "#15803d"},
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            course = db.session.get(Course, course_id)
            self.assertEqual(course.name, "Algorithms")
            self.assertEqual(course.code, "CS 301")
            self.assertEqual(course.color, "#15803d")

        self.client.post(f"/courses/{course_id}/delete")
        with self.app.app_context():
            course = db.session.get(Course, course_id)
            self.assertIsNotNone(course.deleted_at)

        response = self.client.get("/courses/")
        self.assertNotIn(b"CS 301", response.data)

        self.client.post(f"/recently-deleted/course/{course_id}/restore")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Course, course_id).deleted_at)

    def test_course_delete_keeps_tasks_and_study_sessions(self):
        course_id = self.make_course()
        task_id = self.make_task(course_id=str(course_id))
        uid = self.user_id()
        self.add_session(uid, date.today(), 40, course_id=course_id)

        self.client.post(f"/courses/{course_id}/delete")

        with self.app.app_context():
            course = db.session.get(Course, course_id)
            self.assertIsNotNone(course.deleted_at)
            self.assertEqual(db.session.get(Task, task_id).course_id, course_id)
            session = StudySession.query.filter_by(user_id=uid).first()
            self.assertEqual(session.course_id, course_id)

    def test_course_resources_link_and_file(self):
        course_id = self.make_course()

        self.client.post(
            f"/courses/{course_id}/resources",
            data={"title": "Course outline", "kind": "link", "link_url": "example.com/outline"},
        )
        with self.app.app_context():
            link = CourseResource.query.filter_by(title="Course outline").first()
            self.assertEqual(link.link_url, "https://example.com/outline")

        self.client.post(
            f"/courses/{course_id}/resources",
            data={
                "title": "Lecture notes",
                "kind": "file",
                "file": (io.BytesIO(b"hello notes"), "notes.txt"),
            },
            content_type="multipart/form-data",
        )
        with self.app.app_context():
            upload = CourseResource.query.filter_by(title="Lecture notes").first()
            upload_id = upload.id
            stored = upload.stored_name
            self.assertTrue(stored.endswith(".txt"))

        response = self.client.get(
            f"/courses/{course_id}/resources/{upload_id}/download"
        )
        self.assertEqual(response.data, b"hello notes")

        self.client.post(f"/courses/{course_id}/resources/{upload_id}/delete")
        with self.app.app_context():
            upload = db.session.get(CourseResource, upload_id)
            self.assertIsNotNone(upload.deleted_at)

        response = self.client.get(
            f"/courses/{course_id}/resources/{upload_id}/download"
        )
        self.assertEqual(response.status_code, 404)

        self.client.post(f"/recently-deleted/resource/{upload_id}/restore")
        response = self.client.get(
            f"/courses/{course_id}/resources/{upload_id}/download"
        )
        self.assertEqual(response.data, b"hello notes")

        self.client.post(f"/courses/{course_id}/resources/{upload_id}/delete")
        self.client.post(f"/recently-deleted/resource/{upload_id}/purge")
        with self.app.app_context():
            self.assertIsNone(db.session.get(CourseResource, upload_id))

    # ---------- schedule ----------

    def test_schedule_crud_and_validation(self):
        course_id = self.make_course()
        other_id = self.make_course(name="Operating Systems", code="CS 310")

        self.client.post(
            "/schedule/new",
            data={
                "course_id": course_id,
                "day_of_week": 0,
                "start_time": "09:00",
                "end_time": "10:30",
                "instructor": "Prof. Reyes",
                "room": "Room 204",
            },
        )
        with self.app.app_context():
            entry = ClassSchedule.query.first()
            entry_id = entry.id
            self.assertEqual(entry.day_of_week, 0)
            self.assertEqual(entry.start_time.strftime("%H:%M"), "09:00")
            self.assertEqual(entry.room, "Room 204")

        # The same course can meet again on a different weekday.
        self.client.post(
            "/schedule/new",
            data={
                "course_id": course_id,
                "day_of_week": 2,
                "start_time": "13:00",
                "end_time": "14:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(ClassSchedule.query.count(), 2)

        # A different course cannot overlap the first meeting.
        self.client.post(
            "/schedule/new",
            data={
                "course_id": other_id,
                "day_of_week": 0,
                "start_time": "10:00",
                "end_time": "11:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(ClassSchedule.query.count(), 2)

        # Back-to-back classes are allowed.
        self.client.post(
            "/schedule/new",
            data={
                "course_id": other_id,
                "day_of_week": 0,
                "start_time": "10:30",
                "end_time": "12:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(ClassSchedule.query.count(), 3)

        # An end time before the start is rejected.
        self.client.post(
            f"/schedule/{entry_id}/edit",
            data={
                "course_id": course_id,
                "day_of_week": 1,
                "start_time": "11:00",
                "end_time": "10:00",
            },
        )
        with self.app.app_context():
            entry = db.session.get(ClassSchedule, entry_id)
            self.assertEqual(entry.day_of_week, 0)

        # Editing one meeting leaves its sibling untouched.
        self.client.post(
            f"/schedule/{entry_id}/edit",
            data={
                "course_id": course_id,
                "day_of_week": 3,
                "start_time": "15:00",
                "end_time": "16:00",
            },
        )
        with self.app.app_context():
            self.assertEqual(db.session.get(ClassSchedule, entry_id).day_of_week, 3)
            sibling = ClassSchedule.query.filter(
                ClassSchedule.id != entry_id,
                ClassSchedule.course_id == course_id,
            ).first()
            self.assertEqual(sibling.day_of_week, 2)

        self.client.post(f"/schedule/{entry_id}/delete")
        with self.app.app_context():
            entry = db.session.get(ClassSchedule, entry_id)
            self.assertIsNotNone(entry.deleted_at)
            self.assertEqual(ClassSchedule.query.filter_by(deleted_at=None).count(), 2)

        response = self.client.get("/schedule/")
        self.assertEqual(
            response.data.count(
                b'data-confirm-title="Move class meeting to Recently Deleted?"'
            ),
            2,
        )

    # ---------- tasks ----------

    def test_task_order_priority_and_completion(self):
        course_id = self.make_course()
        high_id = self.make_task("High priority essay", "high", course_id=str(course_id))
        self.make_task("Medium reading", "medium")
        self.make_task("Low tidy notes", "low")

        response = self.client.get("/tasks/")
        html = response.data
        self.assertLess(html.index(b"High priority essay"), html.index(b"Medium reading"))
        self.assertLess(html.index(b"Medium reading"), html.index(b"Low tidy notes"))
        self.assertIn(b"Pinned", html)

        self.client.post(f"/tasks/{high_id}/complete")
        with self.app.app_context():
            self.assertTrue(db.session.get(Task, high_id).completed)

        response = self.client.get("/tasks/")
        self.assertIn(b"Completed", response.data)

    def test_task_edit(self):
        task_id = self.make_task("Draft")
        self.client.post(
            f"/tasks/{task_id}/edit",
            data={
                "title": "Final draft",
                "priority": "high",
                "description": "Rewrite the intro",
                "deadline": "2027-01-05T17:00",
            },
        )
        with self.app.app_context():
            task = db.session.get(Task, task_id)
            self.assertEqual(task.title, "Final draft")
            self.assertEqual(task.priority, "high")
            self.assertEqual(task.description, "Rewrite the intro")
            self.assertEqual(task.deadline, datetime(2027, 1, 5, 17, 0))

    def test_soft_delete_restore_purge_and_clear(self):
        task_id = self.make_task("Disposable task")

        self.client.post(f"/tasks/{task_id}/delete")
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Task, task_id).deleted_at)

        response = self.client.get("/tasks/")
        self.assertNotIn(b"Disposable task", response.data)

        response = self.client.get("/tasks/deleted")
        self.assertIn(b"Disposable task", response.data)
        self.assertIn(b"Deleted", response.data)

        self.client.post(f"/tasks/{task_id}/restore")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Task, task_id).deleted_at)

        self.client.post(f"/tasks/{task_id}/delete")
        self.client.post(f"/tasks/{task_id}/purge")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Task, task_id))

        self.make_task("Clear me one")
        self.make_task("Clear me two")
        with self.app.app_context():
            ids = [
                task.id
                for task in Task.query.filter(
                    Task.title.in_(["Clear me one", "Clear me two"])
                ).all()
            ]
        for task_id in ids:
            self.client.post(f"/tasks/{task_id}/delete")

        self.client.post("/tasks/deleted/clear")
        with self.app.app_context():
            self.assertEqual(Task.query.filter(Task.deleted_at.isnot(None)).count(), 0)

    def test_deleted_tasks_are_excluded_from_dashboard_and_counts(self):
        task_id = self.make_task("Ghost task")
        uid = self.user_id()
        self.client.post(f"/tasks/{task_id}/delete")

        response = self.client.get("/dashboard")
        self.assertNotIn(b"Ghost task", response.data)
        with self.app.app_context():
            self.assertEqual(pending_task_count(uid), 0)

    # ---------- timer & statistics ----------

    def test_timer_completion_saves_session_only_when_valid(self):
        course_id = self.make_course()
        response = self.client.post(
            "/timer/complete",
            json={
                "duration_minutes": 90,
                "course_id": course_id,
                "source": "timer",
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["today_label"], "1h 30m")
        self.assertTrue(body["goal_reached"])

        with self.app.app_context():
            session = StudySession.query.first()
            self.assertEqual(session.duration_minutes, 90)
            self.assertEqual(session.course_id, course_id)

        response = self.client.get("/timer/")
        self.assertIn(b"1h 30m", response.data)
        self.assertIn(b"is-lit", response.data)

        invalid = self.client.post("/timer/complete", json={"duration_minutes": 0})
        self.assertEqual(invalid.status_code, 400)
        with self.app.app_context():
            self.assertEqual(StudySession.query.count(), 1)

    def test_manual_study_time_is_saved(self):
        self.client.post(
            "/timer/manual",
            data={"duration_minutes": 45, "course_id": ""},
            follow_redirects=True,
        )
        with self.app.app_context():
            session = StudySession.query.first()
            self.assertEqual(session.duration_minutes, 45)
            self.assertEqual(session.source, "manual")

    def test_streaks_require_an_hour_per_day(self):
        uid = self.user_id()
        today = date.today()
        for offset in range(3):
            self.add_session(uid, today - timedelta(days=offset), 60)

        with self.app.app_context():
            self.assertEqual(current_streak(uid), 3)
            self.assertGreaterEqual(longest_streak(uid), 3)

        # A 59-minute day does not qualify.
        uid2_day = today - timedelta(days=4)
        self.add_session(uid, uid2_day, 59)
        with self.app.app_context():
            self.assertEqual(current_streak(uid), 3)

    def test_analytics_uses_recorded_sessions(self):
        uid = self.user_id()
        start = week_start_for(date.today())
        self.add_session(uid, start, 60)
        self.add_session(uid, start + timedelta(days=1), 30)

        with self.app.app_context():
            data = weekly_analytics(uid, start)
            self.assertEqual(data["total_minutes"], 90)
            self.assertEqual(data["sessions"], 2)
            self.assertEqual(data["best_day"], "Monday")

        response = self.client.get("/analytics/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"1h 30m", response.data)
        self.assertIn(b"Monday", response.data)

    # ---------- settings ----------

    def test_theme_audio_and_goal_preferences_persist(self):
        response = self.client.post(
            "/settings/theme",
            data={"theme": "ocean", "next": "/courses/"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.first().theme, "ocean")

        response = self.client.get("/dashboard")
        self.assertIn(b'data-theme="ocean"', response.data)

        self.client.post(
            "/settings/theme",
            data={"theme": "not-a-theme", "next": "/dashboard"},
        )
        with self.app.app_context():
            self.assertEqual(User.query.first().theme, "ocean")

        self.client.post(
            "/settings/audio",
            data={
                "alarm_sound": "bell",
                "alarm_volume": "40",
                "alarm_muted": "on",
                "ambient_sound": "rain",
                "ambient_volume": "20",
            },
        )
        with self.app.app_context():
            user = User.query.first()
            self.assertEqual(user.alarm_sound, "bell")
            self.assertEqual(user.alarm_volume, 40)
            self.assertTrue(user.alarm_muted)
            self.assertEqual(user.ambient_sound, "rain")
            self.assertEqual(user.ambient_volume, 20)

        self.client.post("/settings/goal", data={"weekly_goal_hours": "12.5"})
        with self.app.app_context():
            self.assertEqual(User.query.first().weekly_goal_hours, 12.5)

    def test_analytics_chart_preference_switches_and_persists(self):
        response = self.client.post(
            "/settings/chart",
            data={"chart_type": "pie"},
            headers={"X-Requested-With": "fetch"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["chart_type"], "pie")
        with self.app.app_context():
            self.assertEqual(User.query.first().analytics_chart, "pie")

        response = self.client.get("/analytics/")
        self.assertIn(b'id="chartType"', response.data)
        self.assertIn(b'data-chart-type="pie"', response.data)
        self.assertIn(b'value="pie"', response.data)
        self.assertIn(b"Daily summary", response.data)

        self.client.post(
            "/settings/chart",
            data={"chart_type": "not-a-chart"},
            headers={"X-Requested-With": "fetch"},
        )
        with self.app.app_context():
            self.assertEqual(User.query.first().analytics_chart, "pie")

    def test_recently_deleted_lists_restores_and_clears_items(self):
        course_id = self.make_course()
        task_id = self.make_task("Trash task")

        self.client.post(f"/tasks/{task_id}/delete")
        response = self.client.get("/recently-deleted/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Trash task", response.data)
        self.assertIn(b"Deleted", response.data)
        self.assertIn(b"Restore", response.data)

        self.client.post(f"/recently-deleted/task/{task_id}/restore")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Task, task_id).deleted_at)

        self.client.post(f"/courses/{course_id}/delete")
        response = self.client.get("/recently-deleted/")
        self.assertIn(b"CS 201", response.data)

        self.client.post(f"/recently-deleted/course/{course_id}/purge")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Course, course_id))

        first = self.make_task("Clear one")
        second = self.make_task("Clear two")
        self.client.post(f"/tasks/{first}/delete")
        self.client.post(f"/tasks/{second}/delete")
        self.client.post("/recently-deleted/clear")
        with self.app.app_context():
            self.assertEqual(Task.query.filter(Task.deleted_at.isnot(None)).count(), 0)

    # ---------- quizzes ----------

    def test_flashcards_and_quiz_flow(self):
        course_id = self.make_course()

        self.client.post(
            "/quizzes/flashcards/new",
            data={"course_id": course_id, "front": "What is a stack?", "back": "LIFO"},
        )
        with self.app.app_context():
            card = Flashcard.query.first()
            card_id = card.id
            self.assertEqual(card.front, "What is a stack?")

        response = self.client.get(f"/quizzes/flashcards?course_id={course_id}")
        self.assertIn(b"What is a stack?", response.data)
        self.assertIn(b"LIFO", response.data)

        self.client.post(
            f"/quizzes/flashcards/{card_id}/edit",
            data={"front": "What is a queue?", "back": "FIFO"},
        )
        with self.app.app_context():
            self.assertEqual(db.session.get(Flashcard, card_id).back, "FIFO")

        self.client.post(f"/quizzes/flashcards/{card_id}/delete")
        response = self.client.get(f"/quizzes/flashcards?course_id={course_id}")
        self.assertNotIn(b"What is a queue?", response.data)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(Flashcard, card_id).deleted_at)

        self.client.post(f"/recently-deleted/card/{card_id}/restore")
        response = self.client.get(f"/quizzes/flashcards?course_id={course_id}")
        self.assertIn(b"What is a queue?", response.data)

        self.client.post(
            "/quizzes/new",
            data={
                "course_id": course_id,
                "title": "Structures check",
                "q_prompt": ["Which structure is LIFO?", "Which is FIFO?"],
                "q_option_a": ["Stack", "Queue"],
                "q_option_b": ["Queue", "Stack"],
                "q_option_c": ["Tree", "Heap"],
                "q_option_d": ["Graph", "List"],
                "q_correct": ["0", "1"],
            },
        )
        with self.app.app_context():
            quiz = Quiz.query.filter_by(title="Structures check").first()
            quiz_id = quiz.id
            questions = QuizQuestion.query.filter_by(quiz_id=quiz.id).order_by(
                QuizQuestion.position
            ).all()
            question_ids = [q.id for q in questions]
            self.assertEqual(len(questions), 2)

        response = self.client.get(f"/quizzes/{quiz_id}")
        self.assertIn(b"Which structure is LIFO?", response.data)

        response = self.client.post(
            f"/quizzes/{quiz_id}/submit",
            data={
                f"q_{question_ids[0]}": "0",
                f"q_{question_ids[1]}": "0",
                "duration_seconds": "125",
            },
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            attempt = QuizAttempt.query.first()
            attempt_id = attempt.id
            self.assertEqual(attempt.score, 1)
            self.assertEqual(attempt.total, 2)
            self.assertEqual(attempt.duration_seconds, 125)

        result = self.client.get(f"/quizzes/attempts/{attempt_id}")
        self.assertIn(b"1/2", result.data)
        self.assertIn(b"Correct answer", result.data)

        history = self.client.get("/quizzes/attempts")
        self.assertIn(b"Structures check", history.data)
        self.assertIn(b"2m 5s", history.data)

        self.client.post(f"/quizzes/{quiz_id}/delete")
        with self.app.app_context():
            quiz = db.session.get(Quiz, quiz_id)
            self.assertIsNotNone(quiz.deleted_at)
            self.assertEqual(QuizAttempt.query.count(), 1)

        response = self.client.get("/quizzes/")
        self.assertNotIn(b"Structures check", response.data)

        self.client.post(f"/recently-deleted/quiz/{quiz_id}/purge")
        with self.app.app_context():
            self.assertIsNone(db.session.get(Quiz, quiz_id))
            self.assertEqual(QuizAttempt.query.count(), 0)

    # ---------- dashboard ----------

    def test_dashboard_shows_upcoming_classes_and_pending_tasks(self):
        course_id = self.make_course()
        self.make_task("Read chapter 4", "high", course_id=str(course_id))

        now = datetime.now()
        if now.hour >= 21:
            day = (now.weekday() + 1) % 7
            start = datetime.combine(now.date() + timedelta(days=1), time(9, 0))
        else:
            day = now.weekday()
            start = now + timedelta(hours=2)
        self.client.post(
            "/schedule/new",
            data={
                "course_id": course_id,
                "day_of_week": day,
                "start_time": start.strftime("%H:%M"),
                "end_time": (start + timedelta(hours=1)).strftime("%H:%M"),
                "room": "Room 120",
            },
        )

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Read chapter 4", response.data)
        self.assertIn(b"CS 201", response.data)
        self.assertIn(b"Welcome back, Demo", response.data)


if __name__ == "__main__":
    unittest.main()
