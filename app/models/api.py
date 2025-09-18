from __future__ import annotations
from typing import Annotated, Any
from pydantic import BaseModel, Field, NonNegativeFloat, PositiveFloat

kW = Annotated[float, Field(ge=0)]


# ---- Requests ----

class StartSessionRequest(BaseModel):
    charger_id: str = Field(..., alias="chargerId")
    connector_id: int = Field(..., alias="connectorId", ge=1)
    vehicle_max_power: PositiveFloat = Field(..., alias="vehicleMaxPower")
    battery_capacity_kwh: PositiveFloat | None = Field(None, alias="batteryCapacityKwh")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class StopSessionRequest(BaseModel):
    consumed_energy_kwh: NonNegativeFloat | None = Field(None, alias="consumedEnergy")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class PowerUpdateRequest(BaseModel):
    consumed_power: kW | None = Field(None, alias="consumedPower")
    vehicle_max_power: PositiveFloat | None = Field(None, alias="vehicleMaxPower")

    model_config = {"populate_by_name": True, "extra": "forbid"}


# ---- Responses ----

class StartSessionResponse(BaseModel):
    session_id: str = Field(..., alias="sessionId")
    allocated_power: kW = Field(..., alias="allocatedPower")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class StopSessionResponse(BaseModel):
    success: bool = True


class PowerUpdateResponse(BaseModel):
    new_allocated_power: kW = Field(..., alias="newAllocatedPower")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class ActiveSessionDTO(BaseModel):
    session_id: str = Field(..., alias="sessionId")
    charger_id: str = Field(..., alias="chargerId")
    connector_id: int = Field(..., alias="connectorId")
    vehicle_max_power: kW = Field(..., alias="vehicleMaxPower")
    offered_power: kW | None = Field(None, alias="offeredPower")
    consumed_power: kW = Field(..., alias="consumedPower")
    allocated_power: kW = Field(..., alias="allocatedPower")

    consumed_energy_kwh: NonNegativeFloat = Field(..., alias="energyKwh")
    battery_capacity_kwh: PositiveFloat = Field(..., alias="batteryCapacityKwh")
    soc_pct: NonNegativeFloat = Field(..., alias="socPct")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class StationTotalsDTO(BaseModel):
    station_kw: kW = Field(..., alias="station")
    by_charger_kw: dict[str, kW] = Field(..., alias="byCharger")

    model_config = {"populate_by_name": True, "extra": "forbid"}


class StationStatusResponse(BaseModel):
    grid_capacity_kw: PositiveFloat = Field(..., alias="gridCapacity")
    aux_load_kw: NonNegativeFloat = Field(..., alias="auxLoad")
    active_sessions: list[ActiveSessionDTO] = Field(..., alias="activeSessions")
    totals: StationTotalsDTO

    # Optional Step 2/3: BESS integration
    battery_soc_kwh: float | None = Field(None, alias="batterySocKwh")
    battery_mode: str | None = Field(None, alias="batteryMode")
    battery_soc_pct: NonNegativeFloat | None = Field(None, alias="batterySocPct")
    battery_capacity_kwh: PositiveFloat | None = Field(None, alias="batteryCapacityKwh")
    battery_power_kw: PositiveFloat | None = Field(None, alias="batteryPowerKw")
    # Power flow breakdown (kW)
    battery_to_station_kw: NonNegativeFloat | None = Field(None, alias="batteryToStationKw")
    station_to_battery_kw: NonNegativeFloat | None = Field(None, alias="stationToBatteryKw")
    grid_import_kw: NonNegativeFloat | None = Field(None, alias="gridImportKw")

    charger_caps: dict[str, float] | None = Field(None, alias="chargerCaps")
    charger_connectors: dict[str, int] | None = Field(None, alias="chargerConnectors")  
    connector_occupancy: dict[str, list[int]] | None = Field(None, alias="connectorOccupancy")

    model_config = {"populate_by_name": True, "extra": "forbid"}
