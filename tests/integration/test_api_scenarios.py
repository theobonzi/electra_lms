# tests/integration/test_api_scenarios.py
from __future__ import annotations
from fastapi.testclient import TestClient
from typing import Tuple
from app.models.station import StationConfig, ChargerConfig
from app import state

def _start(client: TestClient, charger_id: str, connector_id: int, vmax: float) -> Tuple[str, float]:
    resp = client.post(
        "/sessions",
        json={"chargerId": charger_id, "connectorId": connector_id, "vehicleMaxPower": vmax},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["sessionId"], data["allocatedPower"]


def _stop(client: TestClient, sid: str) -> None:
    resp = client.post(f"/sessions/{sid}/stop")
    assert resp.status_code == 200, resp.text


def _status(client: TestClient):
    resp = client.get("/station/status")
    assert resp.status_code == 200
    return resp.json()


def test_scenario_1_end_to_end(client: TestClient):
    """
    Scenario 1 E2E:
    - One charger CP001 at 200 kW (from default app config)
    - Start two 150 kW sessions on CP001 connectors 1 and 2
    - Expect ~100 / 100 on that charger, station total = 200
    """
    s1, _ = _start(client, "CP001", 1, 150)
    s2, _ = _start(client, "CP001", 2, 150)

    st = _status(client)
    totals = st["totals"]
    assert abs(totals["byCharger"]["CP001"] - 200.0) < 1e-3

    allocs = {s["sessionId"]: s["allocatedPower"] for s in st["activeSessions"]}
    assert abs(allocs[s1] - 100.0) < 1e-3
    assert abs(allocs[s2] - 100.0) < 1e-3


def test_scenario_2_timeline(client: TestClient):
    """
    Scenario 2 E2E:
    T0: two sessions @150 → ~150 each (vehicle max caps)
    T1: third session @150 → ~132.333 each (station base 397)
    T2: fourth session @150 → ~99.25 each
    T3: stop first → back to ~132.333 each for 3 remaining
    """
    cfg = StationConfig(
        stationId="TEST_S2",
        gridCapacity=400,
        auxLoad=3,
        chargers=[
            ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
            ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
        ],
    )
    state.init_runtime(cfg)

    # T0
    s1, _ = _start(client, "CP001", 1, 150)
    s2, _ = _start(client, "CP002", 1, 150)
    st = _status(client)
    a0 = {s["sessionId"]: s["allocatedPower"] for s in st["activeSessions"]}
    assert abs(a0[s1] - 150.0) < 1e-3
    assert abs(a0[s2] - 150.0) < 1e-3

    # T1
    s3, _ = _start(client, "CP001", 2, 150)
    st = _status(client)
    a1 = [s["allocatedPower"] for s in st["activeSessions"]]
    assert all(abs(x - 132.333) < 1e-2 or abs(x - 132.334) < 1e-2 for x in a1)
    assert abs(st["totals"]["station"] - 397.0) < 1e-2 or st["totals"]["station"] < 397.0 + 1e-6

    # T2
    s4, _ = _start(client, "CP002", 2, 150)
    st = _status(client)
    a2 = [s["allocatedPower"] for s in st["activeSessions"]]
    assert all(abs(x - 99.25) < 1e-2 for x in a2)
    assert abs(st["totals"]["station"] - 397.0) < 1e-2

    # T3
    _stop(client, s1)
    st = _status(client)
    a3 = [s["allocatedPower"] for s in st["activeSessions"]]

    assert len(a3) == 3
    assert all(abs(x - 132.333) < 1e-2 for x in a3)
