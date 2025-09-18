# app/core/allocate.py
from __future__ import annotations
from typing import Dict, List
from app.models.session import Session
from app.models.station import ChargerConfig

def allocate_power(
    sessions: List[Session],
    chargers: List[ChargerConfig],
    grid_capacity_kw: float,
    aux_load_kw: float = 3.0,
) -> Dict[str, float]:
    """
    Step-1 allocator:
    1) Equal split of station base power (grid - aux), capped by each session's vehicle_max_kw
    2) Per-charger clamp (proportional downscale if a charger aggregate exceeds its max)
    3) Station clamp (proportional downscale if total exceeds station base)
    Returns a mapping {session_id: allocated_kw}.
    """
    running = [s for s in sessions if s.status == "RUNNING"]
    if not running:
        return {}
    p_base = max(0.0, grid_capacity_kw - aux_load_kw)

    # 1) Equal split capped by demand
    equal = p_base / len(running) if running else 0.0
    alloc = {s.id: min(s.vehicle_max_kw, equal) for s in running}

    # 2) Per-charger clamp
    charger_caps = {c.id: c.max_power_kw for c in chargers}
    by_charger: dict[str, list[str]] = {}
    for s in running:
        by_charger.setdefault(s.charger_id, []).append(s.id)

    for cid, sids in by_charger.items():
        cap = charger_caps.get(cid, 0.0)
        total = sum(alloc[sid] for sid in sids)
        if total > cap and total > 0:
            ratio = cap / total
            for sid in sids:
                alloc[sid] *= ratio

    # 3) Station clamp
    total_station = sum(alloc.values())
    if total_station > p_base and total_station > 0:
        ratio = p_base / total_station
        for sid in list(alloc.keys()):
            alloc[sid] *= ratio

    # Round for nicer outputs
    return {sid: round(max(0.0, float(kw)), 3) for sid, kw in alloc.items()}
