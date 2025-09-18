"""Load allocation core.

This module implements a fair, incremental allocator that respects:
- station power budget (grid - aux + optional external headroom like BESS)
- charger aggregate caps
- per‑session vehicle maximums

It redistributes remaining headroom iteratively until either the station budget
or local constraints are saturated, producing a stable, easy‑to‑reason mapping
``{session_id: kW}``.
"""

from typing import Dict, List
from app.models.station import ChargerConfig
from app.models.session import Session

def allocate_power(
    sessions: List[Session],
    chargers: List[ChargerConfig],
    grid_capacity_kw: float,
    aux_load_kw: float = 3.0,
    extra_station_kw: float = 0.0,
) -> Dict[str, float]:
    """Compute a power allocation for active sessions.

    Arguments
    - sessions: active session objects (only RUNNING are considered)
    - chargers: static charger caps (shared across connectors)
    - grid_capacity_kw: station grid connection capacity (kW)
    - aux_load_kw: station auxiliaries (kW), subtracted from grid budget
    - extra_station_kw: optional additional headroom (e.g., BESS discharge)

    Returns a mapping ``{session_id: allocated_kw}`` rounded to 3 decimals.
    """
    EPS = 1e-9

    run = [s for s in sessions if getattr(s, "status", "RUNNING") == "RUNNING"]
    if not run:
        return {}

    # Station base power (grid - aux) optionally extended by external headroom
    p_base = max(0.0, float(grid_capacity_kw) - float(aux_load_kw)) + max(0.0, float(extra_station_kw))
    if p_base <= EPS:
        return {}

    # Charger aggregate capacities
    cap_c = {c.id: float(c.max_power_kw) for c in chargers}

    # Lookup helpers
    by_charger: Dict[str, List[str]] = {}
    veh_max: Dict[str, float] = {}
    charger_of: Dict[str, str] = {}

    for s in run:
        by_charger.setdefault(s.charger_id, []).append(s.id)
        # Cap per session: vehicle acceptance and optional charger-offered limit
        cap = float(s.vehicle_max_kw)
        if getattr(s, "offered_kw", None) is not None:
            try:
                cap = min(cap, float(s.offered_kw))
            except Exception:
                pass
        veh_max[s.id] = max(0.0, cap)
        charger_of[s.id] = s.charger_id

    # Allocation state
    alloc: Dict[str, float] = {s.id: 0.0 for s in run}
    active: set[str] = {s.id for s in run}

    # Allocation sums per charger
    sum_c: Dict[str, float] = {cid: 0.0 for cid in cap_c}
    for cid in by_charger:
        sum_c.setdefault(cid, 0.0)

    total_station = 0.0

    while active and total_station < p_base - EPS:
        # Count active sessions per charger
        n_act_c: Dict[str, int] = {cid: 0 for cid in cap_c}
        for sid in active:
            cid = charger_of[sid]
            n_act_c[cid] = n_act_c.get(cid, 0) + 1

        N_active = len(active)
        if N_active == 0:
            break

        # Candidate increments from constraint limits
        deltas = []

        # Station constraint
        deltas.append((p_base - total_station) / N_active)

        # Charger constraints
        for cid, nact in n_act_c.items():
            if nact > 0:
                rem = max(0.0, cap_c.get(cid, 0.0) - sum_c.get(cid, 0.0))
                deltas.append(rem / nact)

        # Vehicle constraints
        for sid in active:
            deltas.append(max(0.0, veh_max[sid] - alloc[sid]))

        # Stop if no positive increment remains (handles numerical jitter)
        δ = min(deltas) if deltas else 0.0
        if δ <= EPS:
            # No clean distribution possible; break to avoid oscillations
            break

        # Apply increment to every active session
        inc_per_sid = {}
        for sid in list(active):
            inc = min(δ, veh_max[sid] - alloc[sid])  # Session safety clamp
            if inc > EPS:
                alloc[sid] += inc
                total_station += inc
                sum_c[charger_of[sid]] = sum_c.get(charger_of[sid], 0.0) + inc
                inc_per_sid[sid] = inc

        # Remove sessions that reached their vehicle cap
        for sid in list(active):
            if veh_max[sid] - alloc[sid] <= EPS:
                active.discard(sid)

        # Remove sessions on chargers that saturated
        for cid in cap_c:
            if sum_c.get(cid, 0.0) >= cap_c[cid] - EPS:
                # Drop every session tied to a saturated charger
                for sid in by_charger.get(cid, []):
                    active.discard(sid)

    # Round for stable outputs
    return {sid: round(max(0.0, float(kw)), 3) for sid, kw in alloc.items()}
