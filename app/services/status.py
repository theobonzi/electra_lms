"""Station status service.

Builds an aggregated, API‑friendly view of the current runtime state:
- active sessions with telemetry
- per‑charger and station totals
- optional battery (BESS) snapshot and instantaneous power flows
"""
from app import state
from app.models.api import ActiveSessionDTO, StationTotalsDTO, StationStatusResponse

def get_status() -> StationStatusResponse:
    cfg = state.get_config()
    sessions = state.list_sessions()

    active = []
    for s in sessions:
        if s.status != "RUNNING":
            continue
        cap = float(s.battery_capacity_kwh or 0.0)
        soc = (s.consumed_energy_kwh / cap * 100.0) if cap > 0 else 0.0

        active.append(
            ActiveSessionDTO(
                sessionId=s.id,
                chargerId=s.charger_id,
                connectorId=s.connector_id,
                vehicleMaxPower=s.vehicle_max_kw,
                offeredPower=s.offered_kw,
                consumedPower=s.consumed_kw,
                allocatedPower=s.allocated_kw,
                energyKwh=round(s.consumed_energy_kwh, 3),
                batteryCapacityKwh=cap,
                socPct=round(min(100.0, soc), 1),
            )
        )

    by_ch = state.totals_by_charger()
    totals = StationTotalsDTO(
        station=round(sum(by_ch.values()), 3),
        byCharger={k: round(v, 3) for k, v in by_ch.items()},
    )

    chargers = state.charger_config_map()
    caps = {cid: c.max_power_kw for cid, c in chargers.items()}
    conns = {cid: c.connectors for cid, c in chargers.items()}
    occ: dict[str, list[int]] = {cid: [] for cid in chargers}
    for s in sessions:
        if s.status == "RUNNING":
            occ.setdefault(s.charger_id, []).append(s.connector_id)

    soc_kwh, bmode = state.battery_status_snapshot()
    batt_cap = None
    batt_pwr = None
    soc_pct = None
    if cfg.battery is not None and soc_kwh is not None:
        batt_cap = float(cfg.battery.capacity_kwh)
        batt_pwr = float(cfg.battery.power_kw)
        if batt_cap > 0:
            soc_pct = max(0.0, min(100.0, (float(soc_kwh) / batt_cap) * 100.0))

    # Battery + grid flows (kW)
    base = max(0.0, float(cfg.grid_capacity_kw) - float(cfg.aux_load_kw))
    total = float(totals.station_kw)
    diff = total - base
    if cfg.battery is not None:
        pwr = float(cfg.battery.power_kw)
        # Compute simple SoC guards for display logic
        # (exact dynamics are applied in state.tick_battery)
        min_soc_kwh = None
        energy_room_kwh = None
        if batt_cap is not None and soc_kwh is not None:
            min_soc_kwh = float(batt_cap) * float(cfg.battery.min_soc_pct) / 100.0
            energy_room_kwh = max(0.0, float(batt_cap) - float(soc_kwh))
        # Charge target guard (optional)
        target_kwh = None
        try:
            if cfg.battery.charge_target_pct is not None and batt_cap is not None:
                target_kwh = float(batt_cap) * float(cfg.battery.charge_target_pct) / 100.0
        except Exception:
            target_kwh = None

        if diff > 0:
            # Battery discharging to support load above base
            # Clamp to zero if SoC at/below min
            can_discharge = True
            if min_soc_kwh is not None and soc_kwh is not None:
                can_discharge = float(soc_kwh) > float(min_soc_kwh) + 1e-9
            b_to_station = max(0.0, min(diff, pwr)) if can_discharge else 0.0
            station_to_b = 0.0
            grid_import = max(0.0, total - b_to_station) + float(cfg.aux_load_kw)
        elif diff < 0:
            # Battery charging using spare base
            # Clamp to zero if already full (no energy room)
            can_charge = True
            if energy_room_kwh is not None:
                can_charge = energy_room_kwh > 1e-9
            if can_charge and target_kwh is not None and soc_kwh is not None:
                if float(soc_kwh) >= float(target_kwh) - 1e-9:
                    can_charge = False
            station_to_b = max(0.0, min(-diff, pwr)) if can_charge else 0.0
            b_to_station = 0.0
            grid_import = max(0.0, total) + station_to_b + float(cfg.aux_load_kw)
        else:
            b_to_station = 0.0
            station_to_b = 0.0
            grid_import = max(0.0, total) + float(cfg.aux_load_kw)
    else:
        # No battery
        b_to_station = 0.0
        station_to_b = 0.0
        grid_import = max(0.0, total) + float(cfg.aux_load_kw)

    return StationStatusResponse(
        gridCapacity=cfg.grid_capacity_kw,
        auxLoad=cfg.aux_load_kw,
        activeSessions=active,
        totals=totals,
        batterySocKwh=soc_kwh,
        batteryMode=bmode,
        batterySocPct=soc_pct,
        batteryCapacityKwh=batt_cap,
        batteryPowerKw=batt_pwr,
        batteryToStationKw=b_to_station,
        stationToBatteryKw=station_to_b,
        gridImportKw=grid_import,
        chargerCaps=caps,
        chargerConnectors=conns,
        connectorOccupancy=occ,
    )
