"""FastAPI app factory and lightweight simulation loop.

The app serves:
- HTTP API (see app.api.routes)
- static UI from /ui

The background simulation ticks every second to:
- set consumed power ~= allocated power per session
- integrate consumed energy and auto‑stop sessions when their local
  battery capacity is reached
- update the optional station BESS SoC based on station load vs base grid
"""
from __future__ import annotations
import os, json, asyncio, time, contextlib
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.models.station import StationConfig, ChargerConfig
from app.api.routes import router
from app import state
from app.services import sessions as svc_sessions

# --- CONFIG LOADER (unchanged) ------------------------------------------------
def _load_config() -> StationConfig:
    path = os.getenv("STATION_CONFIG_PATH", "app/config/station.json")
    if path and os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return StationConfig(**data)
    # fallback default
    return StationConfig(
        stationId="ELECTRA_LOCAL",
        gridCapacity=400,
        auxLoad=3,
        chargers=[
            ChargerConfig(id="CP001", max_power_kw=300, connectors=2),
            ChargerConfig(id="CP002", max_power_kw=300, connectors=2),
        ],
        battery=None,
    )

# --- BACKGROUND SIMULATION LOOP ----------------------------------------------
SIM_TICK_SEC = 1.0  # simulation tick (seconds)

async def _simulation_loop(app: FastAPI) -> None:
    """
    Periodically updates sessions to simulate real consumption.
    - Sets consumed_kw ~= allocated_kw (instantaneous draw).
    - If Session has 'consumed_energy_kwh' and 'battery_capacity_kwh', accumulates energy and auto-stops when full.
    """
    last = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            dt = now - last
            last = now

            # Snapshot sessions (thread-safe helpers inside state)
            sessions = state.list_sessions()

            for s in sessions:
                if getattr(s, "status", None) != "RUNNING":
                    continue

                # 1) match instantaneous power feedback to the setpoint
                state.update_power_feedback(s.id, consumed_kw=s.allocated_kw)

                # 2) accumulate delivered energy (kWh) and auto-stop when full
                delta_kwh = s.allocated_kw * (dt / 3600.0)
                s.consumed_energy_kwh = max(0.0, s.consumed_energy_kwh + delta_kwh)

                cap = getattr(s, "battery_capacity_kwh", 0.0) or 0.0
                if cap > 0.0 and s.consumed_energy_kwh >= cap:
                    state.stop_session(s.id)

            # Update battery SoC from station load profile and trigger reallocation
            # if BESS discharge headroom changed (e.g., SoC reached min limit).
            try:
                pre_headroom = state.battery_available_discharge_kw()
            except Exception:
                pre_headroom = 0.0

            try:
                total_alloc = state.total_station_allocation()
                state.tick_battery(dt, total_alloc)
            except Exception:
                pass

            try:
                post_headroom = state.battery_available_discharge_kw()
            except Exception:
                post_headroom = 0.0

            if abs(pre_headroom - post_headroom) > 1e-6:
                # Headroom changed (notably → 0 when SoC hit min): recompute allocations
                svc_sessions.recompute()

            # Sleep until next tick
            await asyncio.sleep(SIM_TICK_SEC)
    except asyncio.CancelledError:
        # Graceful shutdown
        return

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Start/stop the background simulation loop using FastAPI lifespan."""
    app.state.sim_task = asyncio.create_task(_simulation_loop(app))
    try:
        yield
    finally:
        task = getattr(app.state, "sim_task", None)
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

# --- APP FACTORY --------------------------------------------------------------
def create_app() -> FastAPI:
    app = FastAPI(title="Electra LMS (Step 1)", version="0.1.0", lifespan=lifespan)
    cfg = _load_config()
    state.init_runtime(cfg)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    app.mount("/ui", StaticFiles(directory="ui", html=True), name="ui")

    return app

app = create_app()
