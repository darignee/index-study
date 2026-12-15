import re

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..models import User

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8


def normalize_email(raw: str) -> str:
    return raw.strip().lower()


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    errors: dict[str, str] = {}
    form = {"full_name": "", "email": ""}

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        form = {"full_name": full_name, "email": email}

        if len(full_name) < 2:
            errors["full_name"] = "Please enter your full name."
        elif len(full_name) > 120:
            errors["full_name"] = "That name is too long (120 characters max)."

        if not EMAIL_PATTERN.match(email):
            errors["email"] = "Please enter a valid email address."
        elif User.query.filter_by(email=email).first():
            errors["email"] = "An account with that email already exists."

        if len(password) < MIN_PASSWORD_LENGTH:
            errors["password"] = (
                f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
            )
        elif password != confirm_password:
            errors["confirm_password"] = "Passwords do not match."

        if not errors:
            user = User(full_name=full_name, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()

            flash("Account created. Welcome to Index!", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth/register.html", errors=errors, form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    error = None
    email = ""

    if request.method == "POST":
        email = normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        user = User.query.filter_by(email=email).first()

        # One generic message for both cases so the form cannot be used to
        # discover which email addresses have accounts.
        if user is None or not user.check_password(password):
            error = "Incorrect email or password."
        else:
            login_user(user, remember=remember)
            flash(f"Welcome back, {user.greeting_name}!", "success")

            # Only follow relative paths so ?next= cannot redirect off-site.
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("main.dashboard"))

    return render_template("auth/login.html", error=error, email=email)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    # logout_user() flags a persistent remember cookie for removal in the
    # session; keep that marker while wiping everything else.
    remember_marker = session.get("_remember")
    session.clear()
    if remember_marker:
        session["_remember"] = remember_marker
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))
