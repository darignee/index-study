import unittest

from app import create_app
from app.extensions import db
from config import TestingConfig

SECTIONS = {
    "/dashboard": b"Dashboard",
    "/courses/": b"Courses",
    "/schedule/": b"Schedule",
    "/tasks/": b"Tasks",
    "/focus/": b"Focus mode",
    "/quizzes/": b"Quizzes",
    "/analytics/": b"Analytics",
}


class SectionsTestCase(unittest.TestCase):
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

    def test_every_section_requires_login(self):
        anonymous = self.app.test_client()
        for path in SECTIONS:
            response = anonymous.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/auth/login", response.headers["Location"], path)

    def test_every_section_renders_for_logged_in_user(self):
        for path, heading in SECTIONS.items():
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIn(heading, response.data, path)
            self.assertIn(b"Index", response.data, path)

    def test_top_nav_marks_current_section_active(self):
        response = self.client.get("/tasks/")
        self.assertIn(b'aria-current="page"', response.data)
        self.assertEqual(response.data.count(b'aria-current="page"'), 1)
        self.assertIn(b'href="/tasks/"', response.data)

    def test_top_nav_lists_main_sections_and_focus_mode(self):
        response = self.client.get("/dashboard")
        for label in [
            b">Dashboard<",
            b">Courses<",
            b">Schedule<",
            b">Tasks<",
            b">Quizzes<",
            b">Analytics<",
            b"Focus Mode",
        ]:
            self.assertIn(label, response.data, label)
        self.assertNotIn(b"/timer/", response.data)
        self.assertNotIn(b"bi-stopwatch", response.data)

    def test_timer_section_is_gone_and_focus_mode_is_the_pomodoro(self):
        self.assertEqual(self.client.get("/timer/").status_code, 404)

        dashboard = self.client.get("/dashboard")
        self.assertIn(b"focus-dominant-btn", dashboard.data)

        focus = self.client.get("/focus/")
        self.assertEqual(focus.status_code, 200)
        body = focus.data
        self.assertIn(b"pomodoro-stage", body)
        self.assertIn(b"id=\"timerStart\"", body)
        self.assertIn(b"id=\"focusMinutes\"", body)
        self.assertIn(b"id=\"shortBreakMinutes\"", body)
        self.assertIn(b"id=\"longBreakMinutes\"", body)
        self.assertIn(b"id=\"sessionsBeforeLong\"", body)
        self.assertIn(b"Work or study without distractions.", body)
        self.assertNotIn(b"Relax, stretch, or drink water.", body)
        self.assertNotIn(b"Complete four focus sessions.", body)
        self.assertNotIn(b"pomodoro-guide", body)
        self.assertNotIn(b"Exit focus", body)
        self.assertNotIn(b"Full timer", body)
        self.assertNotIn(b"Background sound", body)
        self.assertNotIn(b"Play my background sound", body)
        self.assertNotIn(b"ambientEnable", body)
        self.assertNotIn(b"ambientVolume", body)

    def test_dashboard_is_the_post_login_landing_page(self):
        response = self.client.post(
            "/auth/login",
            data={"email": "demo@index.local", "password": "indexdemo123"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard", response.headers["Location"])

    def test_landing_page_is_simple_and_has_no_dashboard_sections(self):
        self.client.post("/auth/logout")
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)

        self.assertIn(b"Your academic life,", response.data)
        self.assertIn(b"in one index.", response.data)
        self.assertIn(b"Log in", response.data)
        self.assertIn(b"Get started", response.data)
        self.assertIn(b"Create your account", response.data)

        self.assertEqual(response.data.count(b'class="benefit"'), 3)
        for heading in [
            b"Organize your academic life",
            b"Stay focused and productive",
            b"Track your progress",
        ]:
            self.assertIn(heading, response.data)

        for removed in [b"Dashboard", b"Timer and Streaks", b"Flashcards and Quizzes"]:
            self.assertNotIn(removed, response.data)


if __name__ == "__main__":
    unittest.main()
