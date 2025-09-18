# tests/conftest.py
from __future__ import annotations
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app import state
from app.models.station import StationConfig, ChargerConfig


@pytest.fixture
def client() -> TestClient:
    """
    Boot a fresh FastAPI app per test with a deterministic config.
    """
    app = create_app()
    return TestClient(app)


@pytest.fixture
def cfg_1c_200() -> StationConfig:
    """One charger CP001 at 200 kW, 2 connectors; grid 400, aux 3."""
    return StationConfig(
        stationId="TEST_S1",
        gridCapacity=400,
        auxLoad=3,
        chargers=[ChargerConfig(id="CP001", max_power_kw=200, connectors=2)],
    )


@pytest.fixture
def cfg_2c_300() -> StationConfig:
    """Two chargers CP001/CP002 at 300 kW each; grid 400, aux 3."""
    return StationConfig(
        stationId="TEST_S2",
        gridCapacity=400,
        auxLoad=3,
        chargers=[
            ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
            ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
        ],
    )


@pytest.fixture
def reset_runtime(cfg_2c_300):
    """
    Helper to re-init the global runtime with a specific config.
    """
    state.init_runtime(cfg_2c_300)
    return True
