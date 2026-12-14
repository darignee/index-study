"""CSRF protection for regular forms and fetch() requests.

A random token is generated once per browser session. Every form posts it as a
hidden field; JavaScript requests send it in the ``X-CSRF-Token`` header.
"""

import hmac
import secrets

from flask import abort, request, session

HEADER = "X-CSRF-Token"


def csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf() -> None:
    submitted = request.form.get("csrf_token") or request.headers.get(HEADER, "")
    expected = session.get("_csrf_token", "")

    if not expected or not hmac.compare_digest(submitted, expected):
        abort(400, description="Invalid or missing CSRF token.")
