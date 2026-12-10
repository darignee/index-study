from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request
from flask_login import current_user, login_required

from ..services import study_overview, week_start_for, weekly_analytics

analytics_bp = Blueprint("analytics", __name__, url_prefix="/analytics")


@analytics_bp.route("/")
@login_required
def index():
    raw_week = request.args.get("week")
    anchor = None
    if raw_week:
        try:
            anchor = datetime.strptime(raw_week, "%Y-%m-%d").date()
        except ValueError:
            anchor = None

    week_start = week_start_for(anchor)
    data = weekly_analytics(current_user.id, week_start)
    overview = study_overview(current_user.id)

    goal_minutes = max(1, int(round(current_user.weekly_goal_hours * 60)))
    data["goal_minutes"] = goal_minutes
    data["goal_hours"] = current_user.weekly_goal_hours
    data["goal_label"] = f"{current_user.weekly_goal_hours:g}h"
    data["goal_percent"] = min(100, round(data["total_minutes"] / goal_minutes * 100))
    data["goal_remaining"] = max(0, goal_minutes - data["total_minutes"])

    data["prev_week"] = (week_start - timedelta(days=7)).isoformat()
    data["next_week"] = (week_start + timedelta(days=7)).isoformat()
    data["is_current"] = week_start == week_start_for(date.today())
    data["chart_labels"] = [day["short"] for day in data["days"]]
    data["chart_minutes"] = [day["minutes"] for day in data["days"]]
    data["max_minutes"] = max([1] + data["chart_minutes"])
    data["today_index"] = date.today().weekday()

    return render_template(
        "sections/analytics.html", data=data, overview=overview
    )
