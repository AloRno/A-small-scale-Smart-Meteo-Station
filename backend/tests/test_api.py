import os
import tempfile

os.environ["METEO_DB_PATH"] = os.path.join(
    tempfile.mkdtemp(prefix=",meteo-test-"), "test.db"
)
os.environ["METEO_MAX_READINGS"] = "50"  # small cap so the retention test is cheap

import pytest  # noqa: E402
from app import create_app  # noqa: E402
from app import repo, usecases  # noqa: E402


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json["status"] == "ok"


def test_forecast_carries_temperature_stats(client):
    client.post("/api/readings", json={"seq": 50, "temperature": 20.0, "pressure": 1010.0})
    res = client.get("/api/forecast")
    assert res.status_code == 200
    assert res.json["temperature_latest"] is not None
    assert "temperature_avg" in res.json


def test_dashboard_page_renders(client):
    client.post(
        "/api/readings", json={"seq": 60, "temperature": 21.5, "pressure": 1012.0}
    )
    res = client.get("/")
    assert res.status_code == 200
    html = res.data.decode()
    assert "Smart Meteo Station" in html
    assert "21.5" in html          # SSR first paint shows the real value
    assert 'id="fresh-dot"' in html
    assert "waiting for data" in html   # JS switches the pill to live on first poll
    assert 'id="poll-select"' in html  # native select for the poll interval
    assert 'value="5000"' in html
    assert 'id="set-sample-interval"' in html  # settings card with server values
    assert 'id="set-height-asl"' in html
    assert 'id="apply-settings"' in html
    assert 'id="device-id"' in html
    assert "app.js" in html


def test_post_reading_and_history(client):
    res = client.post(
        "/api/readings",
        json={"device_id": "e6614103e74f2a2e", "seq": 1, "temperature": 21.4, "pressure": 1013.2},
    )
    assert res.status_code == 200
    ack = res.json
    assert ack["ok"] is True
    for key in ("sample_interval", "buffer_size", "height_asl", "led"):
        assert key in ack
    assert ack["led"] in ("OFF", "WIFI", "CONNECTED", "WORKING")

    res = client.get("/api/history")
    assert res.status_code == 200
    readings = res.json["readings"]
    assert len(readings) >= 1
    assert readings[-1]["seq"] == 1
    assert readings[-1]["temperature"] == 21.4
    assert readings[-1]["device_id"] == "e6614103e74f2a2e"


def test_post_reading_rejects_bad_packet(client):
    res = client.post("/api/readings", json={"seq": 2, "temperature": 999, "pressure": 1013})
    assert res.status_code == 400
    assert any("temperature" in e for e in res.json["errors"])

    res = client.post("/api/readings", json={"temperature": 20.0, "pressure": 1010.0})
    assert res.status_code == 400
    assert any("seq" in e for e in res.json["errors"])

    res = client.post(
        "/api/readings",
        json={"seq": 3, "temperature": 20.0, "pressure": 1010.0, "device_id": ""},
    )
    assert res.status_code == 400
    assert any("device_id" in e for e in res.json["errors"])


def test_post_reading_rejects_out_of_range_seq(client):
    """The firmware's sequence number is one byte: only [0, 255] is valid."""
    res = client.post(
        "/api/readings", json={"seq": 255, "temperature": 20.0, "pressure": 1010.0}
    )
    assert res.status_code == 200

    res = client.post(
        "/api/readings", json={"seq": 256, "temperature": 20.0, "pressure": 1010.0}
    )
    assert res.status_code == 400
    assert any("seq" in e for e in res.json["errors"])


def test_put_settings_reflected_in_ack(client):
    res = client.put("/api/settings", json={"height_asl": 90, "led_state": "CONNECTED"})
    assert res.status_code == 200
    assert res.json["settings"]["height_asl"] == 90

    res = client.post(
        "/api/readings", json={"seq": 2, "temperature": 20.0, "pressure": 1010.0}
    )
    assert res.status_code == 200
    assert res.json["height_asl"] == 90
    assert res.json["led"] == "CONNECTED"


def test_put_settings_rejects_bad_values(client):
    res = client.put("/api/settings", json={"evil": 1})
    assert res.status_code == 400
    assert any("unknown" in e for e in res.json["errors"])

    res = client.put("/api/settings", json={"led_state": 1})
    assert res.status_code == 400
    assert any("led_state" in e for e in res.json["errors"])

    res = client.put("/api/settings", json={"sample_interval": 0})
    assert res.status_code == 400
    assert any("sample_interval" in e for e in res.json["errors"])

    res = client.put("/api/settings", json={"buffer_size": 0})
    assert res.status_code == 400
    assert any("buffer_size" in e for e in res.json["errors"])


def test_forecast_rising_trend(client, monkeypatch):
    # fresh database so the 3 h Zambretti window holds only these readings
    monkeypatch.setattr(repo, "DB_PATH", tempfile.mktemp(suffix=".db"))
    repo.init_db()
    # rising sequence: smoothed 3 h diff = +2.1 hPa, above the 1.6 threshold
    for i in range(6):
        client.post(
            "/api/readings",
            json={"seq": 10 + i, "temperature": 18.0, "pressure": 1009.0 + i * 0.7},
        )
    res = client.get("/api/forecast")
    assert res.status_code == 200
    body = res.json
    assert body["weather"] in usecases.PRESSURE_LOOKUP_TABLE[usecases.Trend.RISING].values()
    assert body["pressure_delta_hpa"] > 1.6
    assert "light jacket" in body["temperature_hint"]


def test_retention_cap(client):
    """Rows beyond METEO_MAX_READINGS are pruned on insert, newest kept."""
    for i in range(60):
        client.post(
            "/api/readings", json={"seq": i, "temperature": 20.0, "pressure": 1010.0}
        )
    assert len(repo.recent_readings(1000)) == int(os.environ["METEO_MAX_READINGS"])
    kept = repo.recent_readings(1000)
    assert kept[-1]["seq"] == 59  # the newest row survived the prune
    assert kept[0]["seq"] == 60 - int(os.environ["METEO_MAX_READINGS"])  # oldest kept


def _points(pressures):
    """Build reading dicts the way repo returns them, timestamps now."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    return [
        {
            "received_at": now.isoformat(),
            "pressure": p,
        }
        for p in pressures
    ]


def test_zambretti_index_formulas():
    # falling: floor(127 - 0.12 * 1000) = 7
    assert usecases._calculate_zambretti_index(
        usecases.Trend.FALLING, 1000.0
    ) == 7
    assert usecases.PRESSURE_LOOKUP_TABLE[usecases.Trend.FALLING][7] == "Rain at Times, Worse Later"
    # steady: floor(144 - 0.13 * 1000) = 14
    assert usecases._calculate_zambretti_index(
        usecases.Trend.STEADY, 1000.0
    ) == 14
    # rising: floor(185 - 0.16 * 1000) = 25
    assert usecases._calculate_zambretti_index(
        usecases.Trend.RISING, 1000.0
    ) == 25
    assert usecases._calculate_zambretti_index(usecases.Trend.UNKNOWN, 1000.0) is None


def test_zambretti_lookup_tables_are_complete():
    assert set(usecases.PRESSURE_LOOKUP_TABLE[usecases.Trend.FALLING]) == set(range(1, 10))
    assert set(usecases.PRESSURE_LOOKUP_TABLE[usecases.Trend.STEADY]) == set(range(10, 20))
    assert set(usecases.PRESSURE_LOOKUP_TABLE[usecases.Trend.RISING]) == set(range(20, 33))


def test_zambretti_trend_needs_six_points():
    trend, change = usecases._calculate_zambretti_trend(
        _points([1010.0, 1010.1, 1010.2, 1010.3, 1010.4])
    )
    assert trend == usecases.Trend.UNKNOWN
    assert change is None


def test_zambretti_trend_boundaries():
    rising = _points([1009.0 + i * 0.7 for i in range(6)])   # diff = +2.1
    trend, change = usecases._calculate_zambretti_trend(rising)
    assert trend == usecases.Trend.RISING
    assert change > 1.6

    steady = _points([1010.0, 1010.05, 1009.95, 1010.0, 1010.05, 1009.95])
    trend, change = usecases._calculate_zambretti_trend(steady)
    assert trend == usecases.Trend.STEADY

    falling = _points([1010.0 - i * 0.7 for i in range(6)])  # diff = -2.1
    trend, change = usecases._calculate_zambretti_trend(falling)
    assert trend == usecases.Trend.FALLING
    assert change < -1.6


def test_forecast_unknown_without_enough_history(client, monkeypatch):
    # fresh database with no readings at all
    monkeypatch.setattr(repo, "DB_PATH", tempfile.mktemp(suffix=".db"))
    repo.init_db()
    res = client.get("/api/forecast")
    assert res.status_code == 200
    assert res.json["weather"] == "Unable to predict weather"
    assert res.json["pressure_delta_hpa"] is None


def test_forecast_returns_newest_readings_in_order(client, monkeypatch):
    monkeypatch.setattr(repo, "DB_PATH", tempfile.mktemp(suffix=".db"))
    repo.init_db()
    for i in range(30):
        client.post(
            "/api/readings",
            json={"seq": i, "temperature": 10.0 + i, "pressure": 1010.0},
        )
    res = client.get("/api/forecast")
    assert res.status_code == 200
    body = res.json
    seqs = [r["seq"] for r in body["readings"]]
    assert seqs == list(range(6, 30))
    assert body["temperature_latest"] == 39.0


def test_bad_reading_400_still_carries_config(client):
    """A rejected reading must still return current config so the board can recover."""
    client.put("/api/settings", json={"height_asl": 15, "led_state": "WORKING"})
    res = client.post(
        "/api/readings",
        json={"seq": 10, "temperature": 21.0, "pressure": 1124.0},
    )
    assert res.status_code == 400
    assert any("pressure" in e for e in res.json["errors"])
    assert res.json["height_asl"] == 15.0
    for key in ("sample_interval", "buffer_size", "height_asl", "led"):
        assert key in res.json


