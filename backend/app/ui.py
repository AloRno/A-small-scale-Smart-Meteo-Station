"""UI routes: server-rendered dashboard page. Data from repo + usecases only."""

from flask import Blueprint, render_template

from . import repo, usecases

bp = Blueprint("ui", __name__)


@bp.get("/")
def index():
    # Fetch readings from the last three hours
    readings = repo.recent_readings_since(hours=3)
    # Calculate forecast
    forecast = usecases.forecast(readings)
    config = repo.get_config()
    return render_template(
        "index.html",
        readings=readings[-20:],
        forecast=forecast,
        settings=config,
        latest_received_at=readings[-1]["received_at"] if readings else None,
    )
