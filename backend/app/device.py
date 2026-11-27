"""Device API: routes the Raspberry Pi Pico W calls."""

from flask import Blueprint, jsonify, request

from . import repo, usecases

bp = Blueprint("device", __name__)


@bp.post("/api/readings")
def post_reading():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="expected a JSON object"), 400

    errors = usecases.validate_reading(data) # Validates the received packet (POST)
    if errors: # If the validation fails no ACK is sent, it replyies with 400 error.
        return jsonify(errors=errors), 400

    received_at = repo.insert_reading( # Saves the reading on the DB
        seq=int(data["seq"]),
        temperature=float(data["temperature"]),
        pressure=float(data["pressure"]),
        device_id=data.get("device_id"),
    )

    # ACK carries the current config and LED state (the piggyback channel)
    config = repo.get_config() # Reads confing table from the DB
    return jsonify( # Builds and return the HTTP 200 answer
        ok=True,
        received_at=received_at,
        sample_interval=config["sample_interval"],
        buffer_size=int(config["buffer_size"]),
        height_asl=config["height_asl"],
        led=config["led_state"],
    )
