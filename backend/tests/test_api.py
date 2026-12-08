import os
import tempfile

os.environ["METEO_DB_PATH"] = os.path.join(
    tempfile.mkdtemp(prefix=",meteo-test-"), "test.db"
)
os.environ["METEO_MAX_READINGS"] = "50"  # small cap so the retention test is cheap

import pytest  # noqa: E402
from app import create_app  # noqa: E402
from app import repo  # noqa: E402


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


def test_forecast_improving_trend(client):
    # rising sequence
    for i in range(6):
        client.post(
            "/api/readings",
            json={"seq": 10 + i, "temperature": 18.0, "pressure": 1009.9 + i * 0.5},
        )
    res = client.get("/api/forecast")
    assert res.status_code == 200
    assert res.json["weather"] == "improving"
    assert "light jacket" in res.json["temperature_hint"]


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
