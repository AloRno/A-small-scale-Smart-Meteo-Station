"""App API: routes the mobile app calls."""

from flask import Blueprint, jsonify, request

from . import repo, usecases

bp = Blueprint("appapi", __name__)


@bp.get("/api/health")
def health():
    return jsonify(status="ok")


@bp.get("/api/history")
def history():
    limit = request.args.get("limit", default=50, type=int)
    readings = repo.recent_readings(limit=min(max(limit, 1), 1000))
    return jsonify(readings=readings)


@bp.get("/api/forecast")
def forecast():
    # Fetch all readings from the last three hours
    readings = repo.recent_readings_since(hours=3)
    # Only send the last 24 readings to the frontend
    return jsonify(readings=readings[-24:], **usecases.forecast(readings))


@bp.get("/api/settings")
def get_settings():
    return jsonify(settings=repo.get_config())


@bp.put("/api/settings")
def put_settings():
    data = request.get_json(silent=True)
    result = usecases.validate_settings(data)
    if isinstance(result, list):
        return jsonify(errors=result), 400
    repo.update_config(result)
    return jsonify(ok=True, settings=repo.get_config())
