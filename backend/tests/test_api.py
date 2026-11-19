import os
import tempfile

os.environ["METEO_DB_PATH"] = os.path.join(
    tempfile.mkdtemp(prefix=",meteo-test-"), "test.db"
)

import pytest  # noqa: E402
from app import create_app  # noqa: E402


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json["status"] == "ok"


def test_post_reading_and_history(client):
    res = client.post(
        "/api/reading",
        json={"seq": 1, "temperature": 21.4, "pressure": 1013.2},
    )
    assert res.status_code == 200
    ack = res.json
    assert ack["ok"] is True
    for key in ("sample_interval", "buffer_size", "height_asl", "led"):
        assert key in ack

    res = client.get("/api/history")
    assert res.status_code == 200
    readings = res.json["readings"]
    assert len(readings) == 1
    assert readings[-1]["seq"] == 1
    assert readings[-1]["temperature"] == 21.4


def test_post_reading_rejects_bad_packet(client):
    res = client.post("/api/reading", json={"seq": 2, "temperature": 999, "pressure": 1013})
    assert res.status_code == 400
    assert any("temperature" in e for e in res.json["errors"])

    res = client.post("/api/reading", json={"temperature": 20.0, "pressure": 1010.0})
    assert res.status_code == 400
    assert any("seq" in e for e in res.json["errors"])


def test_put_settings_reflected_in_ack(client):
    res = client.put("/api/settings", json={"height_asl": 90, "led_state": 1})
    assert res.status_code == 200
    assert res.json["settings"]["height_asl"] == 90

    res = client.post(
        "/api/reading", json={"seq": 2, "temperature": 20.0, "pressure": 1010.0}
    )
    assert res.status_code == 200
    assert res.json["height_asl"] == 90
    assert res.json["led"] == 1


def test_put_settings_rejects_unknown_key(client):
    res = client.put("/api/settings", json={"evil": 1})
    assert res.status_code == 400
    assert any("unknown" in e for e in res.json["errors"])


def test_forecast_improving_trend(client):
    # rising sequence
    for i in range(6):
        client.post(
            "/api/reading",
            json={"seq": 10 + i, "temperature": 18.0, "pressure": 1009.9 + i * 0.5},
        )
    res = client.get("/api/forecast")
    assert res.status_code == 200
    assert res.json["weather"] == "improving"
    assert "light jacket" in res.json["temperature_hint"]
