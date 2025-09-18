from __future__ import annotations

from fastapi.testclient import TestClient

from app import state
from app.main import create_app
from app.models.station import StationConfig, ChargerConfig


def _status(client: TestClient):
    r = client.get("/station/status")
    assert r.status_code == 200
    return r.json()


def test_battery_charging_and_discharging_flows():
    cfg = StationConfig(
        stationId="BESS_E2E",
        gridCapacity=400,
        auxLoad=3,
        chargers=[
            ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
            ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
        ],
        battery={
            "initialCapacity": 200,
            "power": 100,
            "initialSocKwh": 198,
            "minSocPct": 10,
            "chargeTargetPct": 90,
        },
    )
    client = TestClient(create_app())
    # Override runtime with our test config AFTER app creation to avoid the
    # app's default config replacing our settings.
    state.init_runtime(cfg)

    # No sessions → base spare should charge battery up to its power limit
    s = _status(client)
    assert s["stationToBatteryKw"] is not None
    assert abs(s["stationToBatteryKw"] - 100.0) < 1e-6  # min(base, battery power)
    assert s["gridImportKw"] >= s["auxLoad"]  # grid import includes battery charge + aux

    # Create 3 sessions @150 kW to exceed base and force discharge
    def start(cid, conn, vmax):
        r = client.post("/sessions", json={"chargerId": cid, "connectorId": conn, "vehicleMaxPower": vmax})
        assert r.status_code == 200, r.text
        return r.json()["sessionId"]

    s1 = start("CP001", 1, 150)
    s2 = start("CP001", 2, 150)
    s3 = start("CP002", 1, 150)

    s = _status(client)
    # total ~ 450 (150*3), base 397 → diff ~53 discharge
    assert s["batteryToStationKw"] is not None
    assert s["batteryToStationKw"] > 0
    assert abs(s["gridImportKw"] - (s["totals"]["station"] - s["batteryToStationKw"] + s["auxLoad"])) < 1e-6
