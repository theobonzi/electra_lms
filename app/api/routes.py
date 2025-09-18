"""HTTP routes for the EMS API.

Endpoints:
- GET /station/status: current allocation snapshot and metadata
- POST /sessions: start a session on a (charger, connector)
- POST /sessions/{id}/stop: stop a session
- POST /sessions/{id}/power-update: optional telemetry/demand update
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.services import sessions as svc_sessions
from app.services import status as svc_status
from app.models.api import (
    StartSessionRequest, StartSessionResponse,
    StopSessionResponse, PowerUpdateRequest, PowerUpdateResponse,
    StationStatusResponse,
)

router = APIRouter()

@router.get("/station/status", response_model=StationStatusResponse)
def station_status():
    return svc_status.get_status()

@router.post("/sessions", response_model=StartSessionResponse)
def start_session(req: StartSessionRequest):
    try:
        sess, kw = svc_sessions.start_session(
            charger_id=req.charger_id,
            connector_id=req.connector_id,
            vehicle_max_kw=req.vehicle_max_power,
            battery_capacity_kwh=req.battery_capacity_kwh,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return StartSessionResponse(sessionId=sess.id, allocatedPower=kw)

@router.post("/sessions/{session_id}/stop", response_model=StopSessionResponse)
def stop_session(session_id: str):
    svc_sessions.stop_session(session_id)
    return StopSessionResponse(success=True)

# Optional for later (not required for Step 1)
@router.post("/sessions/{session_id}/power-update", response_model=PowerUpdateResponse)
def power_update(session_id: str, req: PowerUpdateRequest):
    s = svc_sessions.power_update(
        session_id,
        consumed_kw=req.consumed_power,
        vehicle_max_kw=req.vehicle_max_power,
    )
    if not s:
        raise HTTPException(status_code=404, detail="Unknown session")
    return PowerUpdateResponse(newAllocatedPower=s.allocated_kw)
