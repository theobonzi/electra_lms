Architecture
============

Layers
------

- Core allocator: ``app.core.allocate``
- Runtime state: ``app.state``
- Services: ``app.services.sessions`` and ``app.services.status``
- HTTP API: ``app.api.routes`` (FastAPI)
- Models: Pydantic models under ``app.models``
- UI: static HTML under ``ui/`` served from ``/ui``

Data Flow
---------

1. A charger posts a session start → services create a session in state
2. Services call the allocator to compute new setpoints
3. State stores the new allocations
4. UI and API fetch a snapshot via ``/station/status``

Battery (BESS)
--------------

Optional, no hysteresis:

- If SoC% > ``min_soc_pct`` the allocator is given an extra headroom up to
  ``battery.power_kw`` (discharge)
- A 1s simulation loop updates SoC based on station load vs base grid

