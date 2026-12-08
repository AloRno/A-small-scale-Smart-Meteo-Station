"""Domain logic and rules: validation, forecast, clothing hints."""

from datetime import datetime, timedelta, timezone
from enum import Enum
import math
from statistics import mean
from . import repo

TEMP_MIN = -60
TEMP_MAX = 80
PRESSURE_MIN = 800.0
PRESSURE_MAX = 1100.0

# seq wraps at 256 (single byte), so the max valid value is 255.
SEQ_MAX = 255

ALLOWED_SETTINGS = ("sample_interval", "buffer_size", "height_asl", "led_state")
LED_STATES = ("OFF", "WIFI", "CONNECTED", "WORKING")

class Trend(Enum):
    FALLING = 1
    STEADY = 2
    RISING = 3
    UNKNOWN = 4

PRESSURE_LOOKUP_TABLE = {
        Trend.FALLING: {
            1: "Settled Fine",
            2: "Fine Weather",
            3: "Fine, Becoming Less Settled",
            4: "Fairly Fine, Showery Later",
            5: "Showery, Becoming More Unsettled",
            6: "Unsettled, Rain Later",
            7: "Rain at Times, Worse Later",
            8: "Rain at Times, Becoming Very Unsettled",
            9: "Very Unsettled, Rain",
        },
        Trend.STEADY: {
            10: "Settled Fine",
            11: "Fine Weather",
            12: "Fine, Possibly Showers",
            13: "Fairly Fine, Showers Likely",
            14: "Showery, Bright Intervals",
            15: "Changeable, Some Rain",
            16: "Unsettled, Rain at Times",
            17: "Rain at Frequent Intervals",
            18: "Very Unsettled, Rain",
            19: "Stormy, Much Rain",
        },
        Trend.RISING: {
            20: "Settled Fine",
            21: "Fine Weather",
            22: "Becoming Fine",
            23: "Fairly Fine, Improving",
            24: "Fairly Fine, Possibly Showers Early",
            25: "Showery Early, Improving",
            26: "Changeable, Mending",
            27: "Rather Unsettled, Clearing Later",
            28: "Unsettled, Probably Improving",
            29: "Unsettled, Short Fine Intervals",
            30: "Very Unsettled, Finer at Times",
            31: "Stormy, Possibly Improving",
            32: "Stormy, Much Rain",
        },
    }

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
    """
    Classifies the pressure trend over the last three hours.

    The pressure values must already be normalized to sea level.
    """
    # Use last 24 readings for dashboard
    window = readings[-24:]

    # Calculate pressure trend based on last 3 hours
    trend, pressure_change = _calculate_zambretti_trend(repo.recent_readings_since(hours=3))

    # calculate zambretti index (without wind direction) if pressure trend is known and set weather accordingly
    if trend == Trend.UNKNOWN:
        weather = "Unable to predict weather"
    else:
        latest_pressure = readings[-1]["pressure"]
        zambretti_index = _calculate_zambretti_index(trend, latest_pressure)

        weather = PRESSURE_LOOKUP_TABLE[trend].get(zambretti_index, "Could not forecast the weather from available data")
    
    # Temperature data for dashboard
    latest_temperature = (
        window[-1]["temperature"] if window else None
    )

    temperature_average = None
    if window:
        temperature_average = round(
            sum(r["temperature"] for r in window) / len(window), 2
        )

    return {
        "weather": weather,
        "pressure_delta_hpa": pressure_change,
        "temperature_hint": temperature_hint(latest_temperature),
        "temperature_latest": latest_temperature,
        "temperature_avg": temperature_average,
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


def _calculate_zambretti_trend(readings):
    """
    Determine the pressure trend over the last three hours.
    Pressure values must already be normalized to sea level.
    """
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=3)

    # Extract pressure data and time stamps
    points = []

    for reading in readings:
        timestamp = _parse_timestamp(reading["received_at"])

        if timestamp >= cutoff:
            points.append((timestamp, reading["pressure"]))

    points.sort(key=lambda point: point[0])

    # At least 6 data points required
    if len(points) < 6:
        return Trend.UNKNOWN, None

    # Pressure ranges from original zambretti code
    falling_points = _filter_pressure_range(points, 985, 1050)
    steady_points = _filter_pressure_range(points, 960, 1033)
    rising_points = _filter_pressure_range(points, 947, 1030)

    falling_difference = _get_pressure_difference(falling_points)
    steady_difference = _get_pressure_difference(steady_points)
    rising_difference = _get_pressure_difference(rising_points)

    if len(falling_points) >= 2 and falling_difference < -1.6:
        return Trend.FALLING, falling_difference

    if len(rising_points) >= 2 and rising_difference > 1.6:
        return Trend.RISING, rising_difference

    if (
        len(steady_points) >= 2
        and -1.6 < steady_difference < 1.6
    ):
        return Trend.STEADY, steady_difference

    return Trend.UNKNOWN, None


def _get_pressure_difference(points):
    """
    Calculate the pressure difference between the beginning and end
    of the measurement window.

    The average of the first and last three readings reduces
    the influence of individual pressure spikes.
    """
    if len(points) < 2:
        return 0.0

    count = min(3, len(points))

    initial_pressure = mean(
        pressure for _, pressure in points[:count]
    )

    final_pressure = mean(
        pressure for _, pressure in points[-count:]
    )

    return round(final_pressure - initial_pressure, 2)


def _filter_pressure_range(points, min_value, max_value):
    return [
        point for point in points
        if min_value <= point[1] <= max_value
    ]


def _parse_timestamp(value):
    """Parse an ISO timestamp and ensure it is timezone-aware."""
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))

    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    return timestamp

def _calculate_zambretti_index(trend, latest_pressure):
    """
    Calculate the Zambretti index without wind direction.
    Pressure must be in hPa and normalized to sea level.
    """

    if trend == Trend.FALLING:
        return math.floor(127 - 0.12 * latest_pressure)
    elif trend == Trend.STEADY:
        return math.floor(144 - 0.13 * latest_pressure)
    elif trend == Trend.RISING:
        return math.floor(185 - 0.16 * latest_pressure)
    else:
        return None