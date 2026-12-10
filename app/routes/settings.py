from flask import Blueprint, flash, redirect, request, url_for
from flask_login import current_user, login_required

from ..appearance import ALARM_IDS, AMBIENT_IDS, THEME_IDS
from ..extensions import db

settings_bp = Blueprint("settings", __name__, url_prefix="/settings")


def _back(default_endpoint: str = "main.dashboard"):
    target = request.form.get("next") or request.referrer
    if target:
        if target.startswith("/") and not target.startswith("//"):
            return redirect(target)
        if target.startswith(request.host_url):
            return redirect(target)
    return redirect(url_for(default_endpoint))


@settings_bp.route("/theme", methods=["POST"])
@login_required
def theme():
    theme_id = request.form.get("theme", "")
    if theme_id in THEME_IDS:
        current_user.theme = theme_id
        db.session.commit()
        flash("Theme updated.", "success")
    else:
        flash("That theme is not available.", "danger")
    return _back()


@settings_bp.route("/audio", methods=["POST"])
@login_required
def audio():
    alarm = request.form.get("alarm_sound", "chime")
    ambient = request.form.get("ambient_sound", "none")

    if alarm in ALARM_IDS:
        current_user.alarm_sound = alarm
    if ambient in AMBIENT_IDS:
        current_user.ambient_sound = ambient

    try:
        current_user.alarm_volume = max(0, min(100, int(request.form.get("alarm_volume", 70))))
        current_user.ambient_volume = max(0, min(100, int(request.form.get("ambient_volume", 35))))
    except (TypeError, ValueError):
        pass

    current_user.alarm_muted = request.form.get("alarm_muted") == "on"
    db.session.commit()
    flash("Audio preferences saved.", "success")
    return _back("timer.index")


@settings_bp.route("/goal", methods=["POST"])
@login_required
def goal():
    try:
        hours = float(request.form.get("weekly_goal_hours", 10))
    except ValueError:
        hours = 10
    current_user.weekly_goal_hours = max(1, min(168, hours))
    db.session.commit()
    flash("Weekly goal updated.", "success")
    return _back("analytics.index")
