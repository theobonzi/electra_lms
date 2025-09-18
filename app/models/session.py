from __future__ import annotations
from typing import Annotated, Literal
from pydantic import BaseModel, Field, PositiveFloat

kW = Annotated[float, Field(ge=0)]


class Session(BaseModel):
    """
    A charging session bound to a specific connector.
    - allocated_kw: setpoint assigned by the EMS
    - offered_kw: optional limit proposed by the charger
    - consumed_kw: real-time consumption feedback
    """
    id: str = Field(..., description="Session ID (e.g. sess-abc123)")
    charger_id: str = Field(..., description="Parent charger ID")
    connector_id: int = Field(..., ge=1, description="Connector index (1..N)")
    vehicle_max_kw: PositiveFloat = Field(..., description="Max power the vehicle can accept at this moment")
    offered_kw: kW | None = Field(None, description="Optional offered power limit by the charger")
    consumed_kw: kW = Field(0.0, description="Actual consumed power reported by charger")
    allocated_kw: kW = Field(0.0, description="Power allocated by EMS")
    consumed_energy_kwh: float = Field(0.0, description="Energy consumed by the vehicle")
    battery_capacity_kwh: float = Field(60.0, description="Battery capacity")
    status: Literal["RUNNING", "STOPPED"] = "RUNNING"

    model_config = { "populate_by_name": True,"extra": "forbid"}


class Allocation(BaseModel):
    """
    Simplified view of an allocation result.
    Useful for API responses.
    """
    session_id: str = Field(..., alias="sessionId")
    allocated_kw: kW = Field(..., alias="allocatedKw")

    model_config = {"populate_by_name": True, "extra": "forbid"}
