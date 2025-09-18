from __future__ import annotations
from typing import Annotated
from pydantic import BaseModel, Field, NonNegativeFloat, PositiveFloat, field_validator

kW = Annotated[float, Field(ge=0)]
kWh = Annotated[float, Field(ge=0)]
Percent = Annotated[float, Field(ge=0, le=100)]


class ChargerConfig(BaseModel):
    """
    Configuration of a charger.
    - max_power_kw is the total power shared across all connectors.
    """
    id: str = Field(..., min_length=1, description="Charger ID, e.g. CP001")
    max_power_kw: PositiveFloat = Field(..., alias="maxPower", description="Maximum total power (kW)")
    connectors: int = Field(..., ge=1, le=8, description="Number of connectors")

    model_config = {"extra": "ignore", "populate_by_name": True}


class BatteryConfig(BaseModel):
    """
    Configuration of an optional Battery Energy Storage System (BESS).

    Accepts both the assignment JSON style and internal snake_case:
    - capacity_kwh  (alias: initialCapacity)
    - power_kw      (alias: power)
    - initial_soc_kwh (alias: initialSocKwh) [optional, defaults to capacity]

    Optional extras like min SoC and charge target are supported but not required.
    Missing fields fall back to safe defaults so config parsing is not blocking.
    """

    capacity_kwh: PositiveFloat = Field(..., alias="initialCapacity", description="Energy capacity (kWh)")
    power_kw: PositiveFloat = Field(..., alias="power", description="Max charge/discharge power (kW)")
    initial_soc_kwh: kWh | None = Field(None, alias="initialSocKwh", description="Initial state of charge (kWh)")

    # Optional knobs (aliases provided; not required by the assignment)
    min_soc_pct: Percent = Field(10, alias="minSocPct", description="Hard limit: no discharge below this SoC")
    discharge_enable_pct: Percent = Field(20, alias="dischargeEnablePct", description="Allow discharging above this SoC")
    charge_target_pct: Percent = Field(50, alias="chargeTargetPct", description="Target SoC for charging when spare grid power")

    @field_validator("initial_soc_kwh")
    @classmethod
    def default_initial_soc(cls, v, info):
        # If not provided, default to full capacity
        if v is None:
            cap = info.data.get("capacity_kwh")
            if cap is not None:
                return float(cap)
            return 0.0
        return v

    @field_validator("initial_soc_kwh")
    @classmethod
    def soc_not_exceed_capacity(cls, v, info):
        cap = info.data.get("capacity_kwh")
        if cap is not None and v is not None and v > cap:
            raise ValueError("initial_soc_kwh must be ≤ capacity_kwh")
        return v

    model_config = {"extra": "ignore", "populate_by_name": True}


class StationConfig(BaseModel):
    """
    Station configuration (static).
    """
    station_id: str = Field(..., alias="stationId")
    grid_capacity_kw: PositiveFloat = Field(..., alias="gridCapacity", description="Grid connection limit (kW)")
    aux_load_kw: NonNegativeFloat = Field(3.0, alias="auxLoad", description="Station auxiliary load (kW)")
    chargers: list[ChargerConfig]
    battery: BatteryConfig | None = None

    @field_validator("chargers")
    @classmethod
    def unique_charger_ids(cls, chargers: list[ChargerConfig]):
        ids = [c.id for c in chargers]
        if len(ids) != len(set(ids)):
            raise ValueError("Charger ids must be unique")
        return chargers

    model_config = {
        "extra": "ignore",
        "populate_by_name": True,
        "json_schema_extra": {
            "example": {
                "stationId": "ELECTRA_PARIS_15",
                "gridCapacity": 400,
                "auxLoad": 3,
                "chargers": [
                    {"id": "CP001", "max_power_kw": 200, "connectors": 2},
                    {"id": "CP002", "max_power_kw": 200, "connectors": 2},
                    {"id": "CP003", "max_power_kw": 300, "connectors": 2},
                ],
                "battery": {
                    "initialCapacity": 200,
                    "power": 100,
                    "initialSocKwh": 200,
                    "minSocPct": 10,
                    "dischargeEnablePct": 20,
                    "chargeTargetPct": 50
                }
            }
        },
    }
