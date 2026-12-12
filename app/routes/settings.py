from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from ..appearance import ALARM_IDS, AMBIENT_IDS, CHART_IDS, MUSIC_IDS, THEME_IDS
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


@settings_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        nickname = request.form.get("nickname", "").strip()
        if len(nickname) > 60:
            flash("A nickname can be at most 60 characters.", "danger")
        else:
            current_user.nickname = nickname or None
            db.session.commit()
            flash(
                "Nickname saved. Your login name and email were not changed.",
                "success",
            )
        return redirect(url_for("settings.profile"))

    return render_template("sections/profile.html")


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


@settings_bp.route("/music", methods=["POST"])
@login_required
def music():
    music_id = request.form.get("bg_music", "none")
    if music_id in MUSIC_IDS:
        current_user.bg_music = music_id
    else:
        flash("That background music option is not available.", "danger")
        return _back("timer.index")

    try:
        current_user.bg_music_volume = max(
            0, min(100, int(request.form.get("bg_music_volume", 40)))
        )
    except (TypeError, ValueError):
        pass

    current_user.bg_music_enabled = request.form.get("bg_music_enabled") == "on"
    db.session.commit()
    flash("Background music preferences saved.", "success")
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


@settings_bp.route("/chart", methods=["POST"])
@login_required
def chart():
    chart_type = request.form.get("chart_type", "")
    if chart_type in CHART_IDS:
        current_user.analytics_chart = chart_type
        db.session.commit()
        ok = True
    else:
        ok = False

    if request.headers.get("X-Requested-With") == "fetch":
        return jsonify(ok=ok, chart_type=current_user.analytics_chart)

    if ok:
        flash("Chart preference saved.", "success")
    else:
        flash("That chart type is not available.", "danger")
    return _back("analytics.index")
