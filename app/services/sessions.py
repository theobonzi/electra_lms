"""Session service.

Thin coordination layer between API routes, global runtime state, and the
allocator. Keeps the business flow readable and side‑effect boundaries clear.

Responsibilities:
- create/stop sessions (delegated to app.state)
- recompute power allocations on every relevant event
- surface a simple return value to API (allocated kW for newly started session)
"""

from __future__ import annotations
from typing import Optional
from app import state
from app.core.allocate import allocate_power

def start_session(charger_id: str, connector_id: int, vehicle_max_kw: float, battery_capacity_kwh: Optional[float] = None):
    """Create a session, recompute allocations, return (session, allocated_kw)."""
    sess = state.create_session(charger_id, connector_id, vehicle_max_kw, battery_capacity_kwh=battery_capacity_kwh)
    _recompute()
    # Read back from state (avoid poking internal runtime structures)
    s = state.get_session(sess.id)
    return sess, (s.allocated_kw if s else 0.0)

def stop_session(session_id: str) -> None:
    """Stop a session and recompute allocations."""
    state.stop_session(session_id)
    _recompute()

def power_update(session_id: str, *, consumed_kw: float | None = None,
                 vehicle_max_kw: float | None = None,
                 offered_kw: float | None = None):
    """Optional for later: update telemetry and/or dynamic demand, then recompute."""
    s = state.update_power_feedback(session_id,
                                    consumed_kw=consumed_kw,
                                    vehicle_max_kw=vehicle_max_kw,
                                    offered_kw=offered_kw)
    if s:
        _recompute()
    return s

def _recompute() -> None:
    """Run the allocator and persist allocations to state."""
    cfg = state.get_config()
    sessions = state.list_sessions()
    extra_kw = 0.0
    try:
        extra_kw = state.battery_available_discharge_kw()
    except Exception:
        extra_kw = 0.0

    alloc = allocate_power(
        sessions=sessions,
        chargers=list(state.charger_config_map().values()),
        grid_capacity_kw=cfg.grid_capacity_kw,
        aux_load_kw=cfg.aux_load_kw,
        extra_station_kw=extra_kw,
    )
    state.save_allocations(alloc)


def recompute() -> None:
    """Public entrypoint to recompute allocations.

    Useful for internal events (e.g., BESS headroom changes) that are not
    tied to a specific session API call.
    """
    _recompute()
