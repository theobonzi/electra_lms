from __future__ import annotations

from app.core.allocate import allocate_power
from app.models.session import Session
from app.models.station import ChargerConfig


def _s(sid: str, charger: str, conn: int, vmax: float) -> Session:
    return Session(
        id=sid,
        charger_id=charger,
        connector_id=conn,
        vehicle_max_kw=vmax,
        status="RUNNING",
    )


def test_no_sessions_returns_empty():
    alloc = allocate_power([], [ChargerConfig(id="CP001", max_power_kw=200, connectors=2)], 400, 3)
    assert alloc == {}


def test_zero_or_negative_base_results_in_zero_allocation():
    sessions = [_s("s1", "CP001", 1, 150)]
    chargers = [ChargerConfig(id="CP001", max_power_kw=200, connectors=2)]
    # aux >= grid → no base
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=3, aux_load_kw=3)
    assert alloc.get("s1", 0.0) == 0.0
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=2, aux_load_kw=3)
    assert alloc.get("s1", 0.0) == 0.0


def test_per_charger_cap_when_sessions_uneven():
    """
    One charger 200 kW with two sessions at high demand, one charger 100 kW with one session.
    Ensure each charger is capped independently and station budget applies.
    """
    sessions = [
        _s("a", "C1", 1, 200),
        _s("b", "C1", 2, 200),
        _s("c", "C2", 1, 200),
    ]
    chargers = [
        ChargerConfig(id="C1", max_power_kw=200, connectors=2),
        ChargerConfig(id="C2", max_power_kw=100, connectors=1),
    ]
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=400, aux_load_kw=3)
    # C1 total ≤ 200, C2 total ≤ 100, station total ≤ 397
    c1 = alloc["a"] + alloc["b"]
    c2 = alloc["c"]
    assert c1 <= 200 + 1e-6
    assert c2 <= 100 + 1e-6
    assert c1 + c2 <= 397 + 1e-6


def test_vehicle_max_caps_prevent_over_allocation():
    sessions = [
        _s("a", "CP", 1, 50),
        _s("b", "CP", 2, 300),
    ]
    chargers = [ChargerConfig(id="CP", max_power_kw=400, connectors=2)]
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=400, aux_load_kw=3)
    assert abs(alloc["a"] - 50.0) < 1e-6
    assert alloc["b"] <= 347 + 1e-6  # station base after giving 50 to a


def test_extra_station_headroom_applied():
    """If extra_station_kw is provided, allocator can exceed grid-aux by that amount."""
    sessions = [_s("a", "CP", 1, 500)]
    chargers = [ChargerConfig(id="CP", max_power_kw=500, connectors=2)]
    # base = 397, extra = 100 → cap 497
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=400, aux_load_kw=3, extra_station_kw=100)
    assert abs(alloc["a"] - 497.0) < 1e-6

