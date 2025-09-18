Load Management Algorithm
=========================

Objective
---------

Allocate station power fairly to active sessions while respecting:

- Station budget: ``grid_capacity - aux_load (+ optional BESS headroom)``
- Per‑charger caps (shared among their connectors)
- Each vehicle's instantaneous maximum acceptance

Approach
--------

``app.core.allocate.allocate_power`` runs an iterative, fair‑share process:

1. Compute station budget (grid minus aux plus optional BESS headroom)
2. Distribute a common increment to all active sessions
3. Clamp when any limit is reached (vehicle, charger, or station budget)
4. Repeat until no progress is possible

The result is stable and easy to reason about, avoiding oscillations.

Design Rationale
----------------

The allocator favors a deterministic, monotonic growth of every active
session instead of proportional scaling. Granting the same increment to each
session at every loop ensures:

- **Fairness**: identical vehicles share the station budget evenly unless a
  specific limit (charger or vehicle) says otherwise.
- **Predictability**: allocations only ever increase during a cycle, so a
  single slow or capped vehicle cannot trigger oscillations in the rest of the
  fleet.
- **Incremental extensibility**: adding new constraints (for example battery
  discharge headroom) only requires appending another delta limit.

The alternative baseline ``allocate_1`` implementation performs one-off
proportional clamps. While simple, it can produce abrupt drops when a single
charger saturates. The iterative allocator sacrifices a tiny amount of CPU time
for significantly smoother behavior, still well within the small number of
sessions supported by the LMS.

Limitations
-----------

- No priority weights: every running session is treated equally. Adding
  customer tiers would require extending the delta computation with per-session
  factors.
- Charger-level view only: connectors on the same charger share a single cap.
  Phase balancing or per-connector transformer limits are out of scope.
- Static inputs: the allocator assumes the session metadata (vehicle_max_kw,
  offered_kw, headroom from BESS) stays valid for the duration of the loop. If
  telemetry is stale, the result can lag the real hardware capabilities.
- Energy targets use a separate loop: allocation does not consider remaining
  energy to deliver, so the simulator loop is responsible for stopping sessions
  when their battery fills up.
