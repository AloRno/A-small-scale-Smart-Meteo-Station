"""Domain logic and rules: validation, forecast, clothing hints."""

TEMP_MIN = -60
TEMP_MAX = 80
PRESSURE_MIN = 800.0
PRESSURE_MAX = 1100.0

# The firmware's sequence number is a single byte ((seq + 1) % 256)
SEQ_MAX = 255

ALLOWED_SETTINGS = ("sample_interval", "buffer_size", "height_asl", "led_state")
LED_STATES = ("OFF", "WIFI", "CONNECTED", "WORKING")


def validate_reading(data):
    """Returns a list of error strings; empty list means the packet is valid."""
    errors = []
    for key in ("seq", "temperature", "pressure"):
        if key not in data:
            errors.append(f"missing field: {key}")
        elif not isinstance(data[key], (int, float)) or isinstance(data[key], bool):
            errors.append(f"{key} must be a number")
        elif key == "seq" and not 0 <= data[key] <= SEQ_MAX:
            errors.append(f"seq must be between 0 and {SEQ_MAX}")
        elif key == "temperature" and not TEMP_MIN < data[key] < TEMP_MAX:
            errors.append(f"temperature outside range ({TEMP_MIN} to {TEMP_MAX} C)")
        elif key == "pressure" and not PRESSURE_MIN < data[key] < PRESSURE_MAX:
            errors.append(f"pressure outside range ({PRESSURE_MIN} to {PRESSURE_MAX} hPa)")
    device_id = data.get("device_id")
    if device_id is not None and (not isinstance(device_id, str) or not 1 <= len(device_id) <= 64):
        errors.append("device_id must be a string of 1 to 64 characters")
    return errors


def validate_settings(data):
    """Returns a dict of accepted keys or a list of error strings."""
    if not data or not isinstance(data, dict):
        return ["body must be a JSON object with settings keys"]
    errors = []
    values = {}
    for key, value in data.items():
        if key not in ALLOWED_SETTINGS:
            errors.append(f"unknown setting: {key}")
        elif key == "led_state":
            if value not in LED_STATES:
                errors.append(f"led_state must be one of {', '.join(LED_STATES)}")
            else:
                values[key] = value
        elif not isinstance(value, (int, float)) or isinstance(value, bool):
            errors.append(f"{key} must be a number")
        elif key == "sample_interval" and value <= 0:
            errors.append("sample_interval must be greater than 0")
        elif key == "buffer_size" and value < 1:
            errors.append("buffer_size must be 1 or greater")
        elif value < 0:
            errors.append(f"{key} must be 0 or greater")
        else:
            values[key] = value
    return errors if errors else values


def forecast(readings):
    """Classifies recent pressure trend and computes dashboard aggregates.

    Uses the two halves of the received window: the mean pressure of each
    half decides rising (better), falling (worse) or stable.
    """
    window = readings[-24:]
    if len(window) < 4:
        return {
            "weather": "not enough data",
            "temperature_hint": temperature_hint(
                window[-1]["temperature"] if window else None
            ),
            "temperature_latest": window[-1]["temperature"] if window else None,
            "temperature_avg": None,
        }

    half = len(window) // 2
    older = sum(r["pressure"] for r in window[:half]) / half
    newer = sum(r["pressure"] for r in window[half:]) / (len(window) - half)
    delta = newer - older

    THRESHOLD = 0.1  # hPa between the halves counts as a change
    if delta > THRESHOLD:
        weather = "improving"
    elif delta < -THRESHOLD:
        weather = "worsening"
    else:
        weather = "stable"

    return {
        "weather": weather,
        "pressure_delta_hpa": round(delta, 2),
        "temperature_hint": temperature_hint(window[-1]["temperature"]),
        "temperature_latest": window[-1]["temperature"],
        "temperature_avg": round(
            sum(r["temperature"] for r in window) / len(window), 2
        ),
    }


def temperature_hint(temperature):
    """Clothing suggestion from the current temperature."""
    if temperature is None:
        return "no data yet"
    if temperature >= 22:
        return "t-shirt weather"
    if temperature >= 15:
        return "a light jacket is enough"
    if temperature >= 5:
        return "wear a warm jacket"
    return "coat and layers, it is cold"
