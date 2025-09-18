# tests/unit/test_allocator.py
from __future__ import annotations
from app.core.allocate import allocate_power
from app.models.session import Session
from app.models.station import ChargerConfig


def _mk_session(sid: str, charger_id: str, conn: int, vehicle_max: float) -> Session:
    return Session(
        id=sid,
        charger_id=charger_id,
        connector_id=conn,
        vehicle_max_kw=vehicle_max,
        offered_kw=None,
        consumed_kw=0.0,
        allocated_kw=0.0,
        status="RUNNING",
    )


def test_scenario_1_single_charger_200_two_cars():
    """
    Scenario 1: One charger at 200 kW, two cars at 150 kW.
    Expect ~100 + 100, respecting the per-charger cap.
    """
    sessions = [
        _mk_session("s1", "CP001", 1, 150),
        _mk_session("s2", "CP001", 2, 150),
    ]
    chargers = [ChargerConfig(id="CP001", max_power_kw=200, connectors=2)]

    alloc = allocate_power(sessions, chargers, grid_capacity_kw=400, aux_load_kw=3)

    assert abs(alloc["s1"] - 100.0) < 1e-3
    assert abs(alloc["s2"] - 100.0) < 1e-3
    assert abs(sum(alloc.values()) - 200.0) < 1e-3  # station ≤ 397, OK
    assert abs(alloc["s1"] + alloc["s2"] - 200.0) < 1e-3  # CP001 cap respected


def test_equal_split_then_cap_by_vehicle_max_and_station():
    """
    With two 300 kW chargers and two cars at 150 kW each:
    - Base power is 400-3=397, equal split 198.5 but vehicle max caps to 150 → 150/150.
    """
    sessions = [
        _mk_session("a", "CP001", 1, 150),
        _mk_session("b", "CP002", 1, 150),
    ]
    chargers = [
        ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
        ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
    ]
    alloc = allocate_power(sessions, chargers, grid_capacity_kw=400, aux_load_kw=3)

    assert abs(alloc["a"] - 150.0) < 1e-3
    assert abs(alloc["b"] - 150.0) < 1e-3
    assert sum(alloc.values()) <= 397 + 1e-6


def test_three_then_four_sessions_equal_split_with_aux():
    """
    With 3 cars (150 each) and grid 400, aux 3:
    - equal split = 397/3 = 132.333... (no local caps if spread)
    With 4 cars:
    - equal split = 397/4 = 99.25 each (no local caps if spread)
    """
    chargers = [
        ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
        ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
    ]

    # 3 cars
    s3 = [
        _mk_session("a", "CP001", 1, 150),
        _mk_session("b", "CP001", 2, 150),
        _mk_session("c", "CP002", 1, 150),
    ]
    alloc3 = allocate_power(s3, chargers, 400, 3)
    assert abs(alloc3["a"] - 132.333) < 1e-3 or abs(alloc3["b"] - 132.333) < 1e-3 or abs(alloc3["c"] - 132.333) < 1e-3
    assert sum(alloc3.values()) <= 397 + 1e-6

    # 4 cars
    s4 = s3 + [_mk_session("d", "CP002", 2, 150)]
    alloc4 = allocate_power(s4, chargers, 400, 3)
    for sid in ["a", "b", "c", "d"]:
        assert abs(alloc4[sid] - 99.25) < 1e-2
    assert abs(sum(alloc4.values()) - 397.0) < 1e-6
