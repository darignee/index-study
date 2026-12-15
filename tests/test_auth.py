import unittest

from app import create_app
from app.extensions import db
from app.models import User
from config import TestingConfig


class AuthTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def register(self, name="Ada Lovelace", email="ada@example.com",
                 password="correct-horse"):
        return self.client.post(
            "/auth/register",
            data={
                "full_name": name,
                "email": email,
                "password": password,
                "confirm_password": password,
            },
            follow_redirects=True,
        )

    def login(self, email="ada@example.com", password="correct-horse"):
        return self.client.post(
            "/auth/login",
            data={"email": email, "password": password},
            follow_redirects=True,
        )

    def test_registration_creates_user_with_hashed_password(self):
        response = self.register()
        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            user = User.query.filter_by(email="ada@example.com").first()
            self.assertIsNotNone(user)
            self.assertEqual(user.full_name, "Ada Lovelace")
            self.assertNotEqual(user.password_hash, "correct-horse")
            self.assertTrue(user.check_password("correct-horse"))

    def test_email_is_normalized_to_lowercase(self):
        self.register(email="ADA@Example.COM")
        with self.app.app_context():
            self.assertIsNotNone(User.query.filter_by(email="ada@example.com").first())

    def test_duplicate_email_is_rejected(self):
        self.register()
        response = self.register(name="Someone Else", email="ada@example.com")
        self.assertIn(b"already exists", response.data)

        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)

    def test_registration_rejects_short_password(self):
        response = self.register(password="short")
        self.assertIn(b"at least 8 characters", response.data)

        with self.app.app_context():
            self.assertEqual(User.query.count(), 0)

    def test_login_rejects_wrong_password(self):
        self.register()
        response = self.login(password="wrong-password")
        self.assertIn(b"Incorrect email or password", response.data)

    def test_login_and_logout_flow(self):
        self.register()
        response = self.login()
        self.assertIn(b"Dashboard", response.data)

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 200)

        response = self.client.post("/auth/logout", follow_redirects=True)
        self.assertIn(b"logged out", response.data)

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])

    def test_logout_clears_remember_cookie(self):
        self.register()
        response = self.client.post(
            "/auth/login",
            data={
                "email": "ada@example.com",
                "password": "correct-horse",
                "remember": "on",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Dashboard", response.data)

        self.client.post("/auth/logout", follow_redirects=True)

        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])

    def test_dashboard_requires_login(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/auth/login", response.headers["Location"])


if __name__ == "__main__":
    unittest.main()
