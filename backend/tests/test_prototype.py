from app.services import gemini_service
from app.services.simulator import simulator
from tests.conftest import CROP, DEVICE


def run(ticks):
    for _ in range(ticks):
        simulator.tick()


def events(db, actuator):
    return [e["action"] for e in db.tables.get("ActuationEvent", []) if e["actuator_type"] == actuator]


def open_alerts(db):
    return [a for a in db.tables.get("Alert", []) if not a["is_resolved"]]


def test_virtual_pot_sends_telemetry_and_heartbeat(db):
    run(3)
    assert len(db.tables["SensorReading"]) == 3
    assert db.tables["Device"][0]["last_heartbeat"]
    assert not db.tables.get("Alert")


def test_drought_waters_recovers_and_can_trigger_again(db, client):
    for cycle in (1, 2):
        assert client.post(f"/api/v1/devices/{DEVICE}/simulate", json={"scenario": "drought"}).status_code == 204
        run(15)
        assert events(db, "pump") == ["on", "off"] * cycle
        assert not open_alerts(db)
    assert db.tables["SensorReading"][-1]["avg_soil_moisture"] >= 50


def test_low_light_turns_led_on_and_off_without_oscillating(db, client):
    client.post(f"/api/v1/devices/{DEVICE}/simulate", json={"scenario": "low_light"})
    run(80)
    assert events(db, "light") == ["on", "off"]
    # En 80 ciclos el sustrato también se seca: aquí solo interesa la alerta de luz
    assert not [a for a in open_alerts(db) if a["alert_type"] == "LOW_LIGHT"]


def test_manual_pump_raises_moisture(db, client):
    run(1)
    before = db.tables["SensorReading"][-1]["avg_soil_moisture"]
    response = client.post(f"/api/v1/devices/{DEVICE}/actuate", json={"actuator_type": "pump", "action": "on"})
    assert response.status_code == 200
    run(3)
    assert db.tables["SensorReading"][-1]["avg_soil_moisture"] > before + 10


def test_latest_and_history(db, client):
    assert client.get(f"/api/v1/sensor-readings/latest?crop_id={CROP}").status_code == 404
    run(1)
    for i, row in enumerate(db.tables["SensorReading"]):
        row["id"], row["device_id"] = i, DEVICE
    assert client.get(f"/api/v1/sensor-readings/latest?crop_id={CROP}").status_code == 200
    assert len(client.get(f"/api/v1/sensor-readings?crop_id={CROP}&range=day").json()) == 1


def test_long_history_is_downsampled_and_keeps_latest():
    from app.services.history_service import _downsample

    rows = list(range(5000))
    sampled = _downsample(rows)
    assert len(sampled) <= 300 and sampled[-1] == 4999 and sampled == sorted(sampled)


def test_unknown_ids_return_404_not_500(db, client):
    other = "33333333-3333-3333-3333-333333333333"
    assert client.get(f"/api/v1/crops/{other}").status_code == 404
    assert client.delete(f"/api/v1/devices/{other}").status_code == 404


def test_deleting_crop_removes_its_device(db, client):
    assert client.delete(f"/api/v1/crops/{CROP}").status_code == 204
    assert db.tables["Device"] == [] and db.tables["Crop"] == []


class FakeResponse:
    text = (
        '{"diagnosis":"Falta nitrógeno","suggested_treatment":"Abonar","confidence_percentage":80,'
        '"severity":"Moderada","problem_name":"Clorosis","affected_area":"Hojas",'
        '"problem_description":"Hojas amarillas","recommendations":["Abonar"],"prevention_tips":["Rotar"]}'
    )


def test_vision_returns_detail_and_checks_ownership(db, client, monkeypatch):
    calls = []

    async def fake_generate(**kwargs):
        calls.append(kwargs)
        return FakeResponse()

    monkeypatch.setattr(gemini_service._client.aio.models, "generate_content", fake_generate)
    image = {"image": ("hoja.jpg", b"fake", "application/octet-stream")}

    ok = client.post("/api/v1/vision/analyze", data={"crop_id": CROP}, files=image)
    assert ok.status_code == 201
    assert ok.json()["severity"] == "Moderada" and ok.json()["recommendations"] == ["Abonar"]
    assert "severity" not in db.tables["VisionAnalysis"][0]

    foreign = client.post("/api/v1/vision/analyze", data={"crop_id": "33333333-3333-3333-3333-333333333333"}, files=image)
    assert foreign.status_code == 404 and len(calls) == 1


def test_registering_virtual_pot_gives_immediate_reading(db, client):
    db.tables["Device"].clear()
    body = {"crop_id": CROP, "mac_address": "SIM-NEW00001"}
    assert client.post("/api/v1/devices/register", json=body).status_code == 201
    assert len(db.tables["SensorReading"]) == 1
    second = {"crop_id": CROP, "mac_address": "SIM-NEW00002"}
    assert client.post("/api/v1/devices/register", json=second).status_code == 409
