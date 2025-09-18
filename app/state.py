"""Process‑local runtime state and helpers.

This module centralizes the in‑memory state for the take‑home:
- immutable station config
- live sessions and their last allocation
- optional BESS (battery) SoC and mode

It exposes small, thread‑safe helpers to mutate state and compute aggregates.
"""
from __future__ import annotations
from dataclasses import dataclass
from threading import RLock
from typing import Dict, Optional, Iterable
import time
import uuid

from app.models.station import StationConfig, ChargerConfig
from app.models.session import Session


@dataclass
class _Runtime:
    """
    Process-local runtime state.
    """
    config: StationConfig
    sessions: Dict[str, Session]
    allocations: Dict[str, float]
    # Optional BESS runtime state
    battery_soc_kwh: float | None = None
    battery_mode: str | None = None  # "IDLE" | "CHARGING" | "DISCHARGING"


# ---- Global runtime singleton (simple for the take-home) ----
_lock = RLock()
_runtime: Optional[_Runtime] = None


# ---- Bootstrap / teardown -----------------------------------------------------

def init_runtime(config: StationConfig) -> None:
    """Initialize global runtime with a StationConfig."""
    global _runtime
    with _lock:
        soc = None
        mode = None
        if config.battery is not None:
            soc = float(config.battery.initial_soc_kwh)
            mode = "IDLE"
        _runtime = _Runtime(config=config, sessions={}, allocations={}, battery_soc_kwh=soc, battery_mode=mode)


def get_config() -> StationConfig:
    """Return the immutable station config."""
    rt = _ensure()
    return rt.config


# ---- Session management -------------------------------------------------------

def list_sessions() -> list[Session]:
    """Return a snapshot list of active sessions."""
    rt = _ensure()
    with _lock:
        return list(rt.sessions.values())


def get_session(session_id: str) -> Optional[Session]:
    """Return a single session or None."""
    rt = _ensure()
    with _lock:
        return rt.sessions.get(session_id)


def connector_busy(charger_id: str, connector_id: int) -> bool:
    """True if a connector already hosts a RUNNING session."""
    rt = _ensure()
    with _lock:
        for s in rt.sessions.values():
            if s.charger_id == charger_id and s.connector_id == connector_id and s.status == "RUNNING":
                return True
        return False


def create_session(charger_id: str, connector_id: int, vehicle_max_kw: float, battery_capacity_kwh: float | None = None) -> Session:
    """Create a new RUNNING session bound to (charger, connector)."""
    rt = _ensure()
    with _lock:
        cfg_by_id = {c.id: c for c in rt.config.chargers}
        if charger_id not in cfg_by_id:
            raise ValueError(f"Unknown charger: {charger_id}")
        charger_cfg = cfg_by_id[charger_id]

        if connector_id < 1 or connector_id > charger_cfg.connectors:
            raise ValueError(f"Connector {connector_id} out of range for {charger_id} (1..{charger_cfg.connectors})")
        if connector_busy(charger_id, connector_id):
            raise ValueError(f"Connector {charger_id}#{connector_id} already in use")

        sid = f"sess-{uuid.uuid4().hex[:8]}"
        sess = Session(
            id=sid,
            charger_id=charger_id,
            connector_id=connector_id,
            vehicle_max_kw=float(vehicle_max_kw),
            offered_kw=None,
            consumed_kw=0.0,
            allocated_kw=0.0,
            status="RUNNING",
            consumed_energy_kwh=0.0,
            battery_capacity_kwh=battery_capacity_kwh or 60.0,
        )
        rt.sessions[sid] = sess
        rt.allocations[sid] = 0.0
        return sess


def stop_session(session_id: str) -> None:
    """Mark a session as STOPPED and free the connector."""
    rt = _ensure()
    with _lock:
        sess = rt.sessions.get(session_id)
        if not sess:
            return
        sess.status = "STOPPED"
        # Remove from allocations so the allocator won’t consider it.
        rt.allocations.pop(session_id, None)
        # Optionally keep the object for auditing; for the take-home we remove it.
        rt.sessions.pop(session_id, None)


# ---- Allocation persistence ---------------------------------------------------

def save_allocations(mapping: Dict[str, float]) -> None:
    """
    Persist new allocations.
    Called by services after core.allocate() returns a {session_id: kW} mapping.
    """
    rt = _ensure()
    with _lock:
        # Only persist for sessions that still exist and RUNNING
        for sid, kw in mapping.items():
            sess = rt.sessions.get(sid)
            if sess and sess.status == "RUNNING":
                sess.allocated_kw = float(max(0.0, kw))
                rt.allocations[sid] = sess.allocated_kw

        # Zero out any session not present in mapping (defensive; allocator should include all RUNNING sessions)
        for sid, sess in list(rt.sessions.items()):
            if sess.status == "RUNNING" and sid not in mapping:
                sess.allocated_kw = 0.0
                rt.allocations[sid] = 0.0


# ---- Telemetry updates (optional for Step 1) ---------------------------------

def update_power_feedback(session_id: str, *, consumed_kw: float | None = None,
                          vehicle_max_kw: float | None = None,
                          offered_kw: float | None = None) -> Optional[Session]:
    """
    Update session telemetry (consumed power) and optional new limits.
    Useful once you add POST /sessions/{id}/power-update.
    """
    rt = _ensure()
    with _lock:
        sess = rt.sessions.get(session_id)
        if not sess:
            return None
        if consumed_kw is not None:
            sess.consumed_kw = max(0.0, float(consumed_kw))
        if vehicle_max_kw is not None:
            sess.vehicle_max_kw = max(0.0, float(vehicle_max_kw))
        if offered_kw is not None:
            sess.offered_kw = max(0.0, float(offered_kw))
        return sess


# ---- Aggregates / helpers -----------------------------------------------------

def totals_by_charger() -> dict[str, float]:
    """Compute current allocated power per charger."""
    rt = _ensure()
    by = {}
    with _lock:
        for s in rt.sessions.values():
            if s.status != "RUNNING":
                continue
            by.setdefault(s.charger_id, 0.0)
            by[s.charger_id] += s.allocated_kw
    return by


def total_station_allocation() -> float:
    """Compute total allocated power for the station."""
    return sum(totals_by_charger().values())


def charger_config_map() -> dict[str, ChargerConfig]:
    """Fast lookup map for charger configs."""
    cfg = get_config()
    return {c.id: c for c in cfg.chargers}


# ---- Battery helpers (optional BESS) -----------------------------------------

def _battery_present(rt: _Runtime) -> bool:
    return rt.config.battery is not None and rt.battery_soc_kwh is not None


def battery_status_snapshot() -> tuple[float | None, str | None]:
    """Return (soc_kwh, mode) or (None, None) if no battery."""
    rt = _ensure()
    with _lock:
        if not _battery_present(rt):
            return None, None
        return float(rt.battery_soc_kwh or 0.0), (rt.battery_mode or "IDLE")


def _station_base_power(cfg: StationConfig) -> float:
    return max(0.0, float(cfg.grid_capacity_kw) - float(cfg.aux_load_kw))


def battery_available_discharge_kw() -> float:
    """
    Instantaneous discharge capability offered as station headroom (kW).
    No hysteresis: authorize discharge iff SoC% > min_soc_pct.
    Energy dynamics are handled in tick_battery().
    """
    rt = _ensure()
    with _lock:
        if not _battery_present(rt):
            return 0.0
        b = rt.config.battery
        assert b is not None
        cap = float(b.capacity_kwh)
        soc = float(rt.battery_soc_kwh or 0.0)
        if cap <= 0.0:
            return 0.0
        soc_pct = (soc / cap) * 100.0
        if soc_pct <= float(b.min_soc_pct):
            return 0.0
        return float(b.power_kw)


def tick_battery(dt_sec: float, station_alloc_kw: float) -> None:
    """
    Update battery SoC based on current station allocation vs base grid power.
    - If allocation > base: discharge the difference (capped by power and SoC above min).
    - If allocation < base: charge the spare (capped by power and capacity).
    - Else: idle.
    """
    if dt_sec <= 0:
        return
    rt = _ensure()
    with _lock:
        if not _battery_present(rt):
            return

        b = rt.config.battery
        assert b is not None

        base = _station_base_power(rt.config)
        diff = float(station_alloc_kw) - float(base)

        cap_kwh = float(b.capacity_kwh)
        power_kw = float(b.power_kw)
        min_soc_kwh = cap_kwh * float(b.min_soc_pct) / 100.0
        target_pct = getattr(b, "charge_target_pct", None)
        target_kwh = None
        if target_pct is not None:
            try:
                target_kwh = cap_kwh * float(target_pct) / 100.0
            except Exception:
                target_kwh = None
        soc = float(rt.battery_soc_kwh or 0.0)

        if diff > 0:  # need discharge
            discharge_kw = min(diff, power_kw)
            energy_need = discharge_kw * (dt_sec / 3600.0)
            energy_avail = max(0.0, soc - min_soc_kwh)
            if energy_need > energy_avail and discharge_kw > 0:
                # scale down discharge to available energy
                discharge_kw = energy_avail * 3600.0 / max(1e-9, dt_sec)
                energy_need = min(energy_need, energy_avail)

            if discharge_kw > 0:
                soc = max(min_soc_kwh, soc - energy_need)
                rt.battery_mode = "DISCHARGING"
            else:
                rt.battery_mode = "IDLE"
        elif diff < 0:  # spare grid → charge
            # Respect charge target if provided
            can_charge = True
            if target_kwh is not None and soc >= target_kwh - 1e-9:
                can_charge = False

            charge_kw = min(-diff, power_kw) if can_charge else 0.0
            energy_room = max(0.0, cap_kwh - soc)
            # Also respect target_kwh by not charging beyond it
            if can_charge and target_kwh is not None:
                energy_room = min(energy_room, max(0.0, target_kwh - soc))

            energy_gain = min(charge_kw * (dt_sec / 3600.0), energy_room)
            if energy_gain > 0:
                soc = min(cap_kwh, soc + energy_gain)
                rt.battery_mode = "CHARGING"
            else:
                rt.battery_mode = "IDLE"
        else:
            rt.battery_mode = "IDLE"

        rt.battery_soc_kwh = soc


# ---- Internal ----------------------------------------------------------------

def _ensure() -> _Runtime:
    if _runtime is None:
        raise RuntimeError("Runtime not initialized. Call state.init_runtime(config) first.")
    return _runtime
