"""UI routes: server-rendered dashboard page. Data from repo + usecases only."""

from flask import Blueprint, render_template

from . import repo, usecases

bp = Blueprint("ui", __name__)


@bp.get("/")
def index():
    readings = repo.recent_readings(20)
    forecast = usecases.forecast(readings)
    config = repo.get_config()
    return render_template(
        "index.html",
        readings=readings,
        forecast=forecast,
        settings=config,
        latest_received_at=readings[-1]["received_at"] if readings else None,
    )
