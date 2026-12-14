import unittest

from app import create_app
from app.extensions import db
from config import TestingConfig

SECTIONS = {
    "/dashboard": b"Dashboard",
    "/courses/": b"Courses",
    "/schedule/": b"Schedule",
    "/tasks/": b"Tasks",
    "/timer/": b"Timer",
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

    def test_top_nav_lists_exactly_the_seven_sections(self):
        response = self.client.get("/dashboard")
        for label in [
            b">Dashboard<",
            b">Courses<",
            b">Schedule<",
            b">Tasks<",
            b">Timer<",
            b">Quizzes<",
            b">Analytics<",
        ]:
            self.assertIn(label, response.data, label)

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
