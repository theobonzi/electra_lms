HTTP API
========

Base Path
---------

All endpoints are served by FastAPI. Browse interactive docs at ``/docs``.

Endpoints
---------

GET /station/status
    Returns the current station snapshot: active sessions, allocations,
    per‑charger and station totals, and optional BESS telemetry.

POST /sessions
    Start a new session.

    JSON body::

        {"chargerId": "CP001", "connectorId": 1, "vehicleMaxPower": 150}

POST /sessions/{sessionId}/stop
    Stop a session.

POST /sessions/{sessionId}/power-update
    Optional telemetry/demand update for a session.

