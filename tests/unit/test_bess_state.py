from __future__ import annotations

from app import state
from app.models.station import StationConfig, ChargerConfig


def _cfg_with_battery(initial_soc_kwh: float = 100.0) -> StationConfig:
    return StationConfig(
        stationId="BESS_TEST",
        gridCapacity=400,
        auxLoad=3,
        chargers=[
            ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
            ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
        ],
        battery={
            "initialCapacity": 200,
            "power": 100,
            "initialSocKwh": initial_soc_kwh,
            "minSocPct": 10,
            "chargeTargetPct": 90,
        },
    )


def test_battery_available_discharge_kw_thresholds():
    # Below or equal to min_soc → no discharge headroom
    cfg = _cfg_with_battery(initial_soc_kwh=20.0)  # 10% of 200kWh
    state.init_runtime(cfg)
    assert state.battery_available_discharge_kw() == 0.0

    # Above min_soc → up to power_kw available
    cfg = _cfg_with_battery(initial_soc_kwh=120.0)
    state.init_runtime(cfg)
    assert abs(state.battery_available_discharge_kw() - 100.0) < 1e-6


def test_tick_battery_discharge_and_charge_do_not_cross_limits():
    cfg = _cfg_with_battery(initial_soc_kwh=120.0)  # 60%
    state.init_runtime(cfg)

    base = cfg.grid_capacity_kw - cfg.aux_load_kw  # 397

    # 1) Discharge: station allocation exceeds base by 50 kW for 1 hour
    state.tick_battery(3600.0, base + 50.0)
    soc_kwh, mode = state.battery_status_snapshot()
    assert mode == "DISCHARGING"
    # 50 kWh discharged
    assert abs((soc_kwh or 0) - (120.0 - 50.0)) < 1e-6

    # 2) Charge: station allocation 100 kW below base for 0.5 hour
    state.tick_battery(1800.0, base - 100.0)
    soc_kwh, mode = state.battery_status_snapshot()
    assert mode == "CHARGING"
    # 50 kWh charged back
    assert abs((soc_kwh or 0) - 120.0) < 1e-6

    # 3) Enforce min SoC when discharging hard
    # Now attempt to discharge more energy than available above 10% (20 kWh)
    # Ask for 200 kW over base for 1 hour, but power cap is 100 kW and energy above min is 100 kWh
    state.tick_battery(3600.0, base + 200.0)
    soc_kwh, mode = state.battery_status_snapshot()
    assert mode in ("DISCHARGING", "IDLE")
    # Cannot drop below 20 kWh (min 10%)
    assert (soc_kwh or 0) >= 20.0 - 1e-6

