Overview
========

This project implements a simplified station Energy Management System (EMS):

- Distributes power across active EV charging sessions
- Respects grid capacity and per‑charger limits
- Optionally leverages a Battery Energy Storage System (BESS) as extra headroom
- Exposes a small HTTP API and a live UI

Design Goals
------------

- Keep the allocator simple and predictable
- Keep the state and service layers thin and readable
- Provide end‑to‑end tests for core scenarios

