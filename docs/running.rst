Running & Testing
=================

Run the app
-----------

.. code-block:: bash

   uvicorn app.main:app --reload

Open the live UI at ``http://127.0.0.1:8000/ui``.

Configuration
-------------

- Default config: ``app/config/station.json``
- Override with ``STATION_CONFIG_PATH`` environment variable

Tests
-----

.. code-block:: bash

   pytest -q -c tests/pytest.ini

Building the docs
-----------------

Install Sphinx (once):

.. code-block:: bash

   pip install sphinx

Build HTML:

.. code-block:: bash

   sphinx-build -b html docs docs/_build/html

Open ``docs/_build/html/index.html`` in your browser.

