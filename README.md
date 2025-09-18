# Electra LMS

A simple Energy Management System (EMS) for EV charging stations. It balances
power across active sessions within grid limits, with optional BESS support, a
small HTTP API, and a live UI.

Quick Start
-----------

1) Install dependencies (FastAPI, etc.) and run:

```
uvicorn app.main:app --reload
```

2) Open the UI at:

```
http://127.0.0.1:8000/ui
```

Documentation
-------------

Sphinx docs live under ``docs/``. To build locally:

```
pip install sphinx
sphinx-build -b html docs docs/_build/html
```

Open ``docs/_build/html/index.html``.

Tests
-----

```
pytest -q -c tests/pytest.ini
```
