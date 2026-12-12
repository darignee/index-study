from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from ..appearance import CHART_IDS
from ..services import study_overview, week_start_for, weekly_analytics

analytics_bp = Blueprint("analytics", __name__, url_prefix="/analytics")


def _anchor():
    raw_week = request.args.get("week")
    if not raw_week:
        return None
    try:
        return datetime.strptime(raw_week, "%Y-%m-%d").date()
    except ValueError:
        return None


def _week_payload(week_start: date) -> dict:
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
    data["chart_dates"] = [day["date"].strftime("%a, %b %d") for day in data["days"]]
    data["chart_values"] = [day["label"] for day in data["days"]]
    data["max_minutes"] = max([1] + data["chart_minutes"])
    data["today_index"] = date.today().weekday()
    data["week_iso"] = week_start.isoformat()
    data["chart_type"] = (
        current_user.analytics_chart
        if current_user.analytics_chart in CHART_IDS
        else "bar"
    )

    from ..academics import goal_summary

    data["goal_history"] = [
        goal_summary(current_user.id, day["date"]) for day in data["days"]
    ]
    data["goal_days"] = [row for row in data["goal_history"] if row.total]
    data["goal_completed"] = sum(row.completed for row in data["goal_days"])
    data["goal_total"] = sum(row.total for row in data["goal_days"])
    return data, overview


@analytics_bp.route("/")
@login_required
def index():
    week_start = week_start_for(_anchor())
    data, overview = _week_payload(week_start)
    return render_template(
        "sections/analytics.html", data=data, overview=overview
    )


@analytics_bp.route("/data")
@login_required
def data():
    """JSON feed used to refresh the chart without reloading the page."""
    week_start = week_start_for(_anchor())
    payload, _ = _week_payload(week_start)
    return jsonify(
        {
            "week_iso": payload["week_iso"],
            "labels": payload["chart_labels"],
            "dates": payload["chart_dates"],
            "minutes": payload["chart_minutes"],
            "values": payload["chart_values"],
            "total_minutes": payload["total_minutes"],
            "total_label": payload["total_label"],
            "sessions": payload["sessions"],
            "average_label": payload["average_label"],
            "best_day": payload["best_day"],
            "best_label": payload["best_label"],
            "consistency_percent": payload["consistency_percent"],
            "studied_days": payload["studied_days"],
            "qualifying_days": payload["qualifying_days"],
            "chart_type": payload["chart_type"],
        }
    )
