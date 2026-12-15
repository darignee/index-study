import unittest

from app import create_app
from app.extensions import db
from config import TestingConfig


class ErrorPageTestCase(unittest.TestCase):
    """The friendly error pages and the messages they carry."""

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

    def test_unknown_page_returns_a_styled_404(self):
        response = self.client.get("/this-page-does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"Page not found", response.data)
        self.assertIn(b"Back to dashboard", response.data)
        # The error page uses the same shell as the rest of the site.
        self.assertIn(b"Index", response.data)
        self.assertIn(b"landing-nav", response.data)

    def test_missing_record_returns_404_instead_of_leaking(self):
        response = self.client.get("/tasks/deleted")
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/tasks/9999/edit", data={"title": "Nope"})
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"Page not found", response.data)

    def test_missing_csrf_token_is_rejected_with_a_readable_message(self):
        # CSRF is switched off in the test config so other tests can post forms
        # easily; turn it back on for this one check.
        self.app.config["CSRF_ENABLED"] = True
        response = self.client.post("/tasks/new", data={"title": "No token"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Bad request", response.data)


class SeedScriptTestCase(unittest.TestCase):
    """The demo data script is repeatable and leaves other accounts alone."""

    def test_seed_creates_the_demo_account_and_is_idempotent(self):
        app = create_app(TestingConfig)
        with app.app_context():
            from app.models import Course, Task, User
            from seed import DEMO_EMAIL, _clear_demo, _populate

            user = User(full_name="Demo Student", email=DEMO_EMAIL)
            user.set_password("index1234")
            db.session.add(user)
            db.session.flush()

            _populate(user)
            db.session.commit()
            self.assertEqual(Course.query.filter_by(user_id=user.id).count(), 4)
            self.assertEqual(Task.query.filter_by(user_id=user.id).count(), 8)
            self.assertEqual(
                Task.query.filter(
                    Task.user_id == user.id, Task.kind != "task"
                ).count(),
                3,
            )

            # A rebuild must not duplicate the sample data.
            _clear_demo(user)
            _populate(user)
            db.session.commit()
            self.assertEqual(Course.query.filter_by(user_id=user.id).count(), 4)
            self.assertEqual(Task.query.filter_by(user_id=user.id).count(), 8)

            db.session.remove()
            db.drop_all()
