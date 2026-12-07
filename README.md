# WowBerg

WowBerg collects World of Warcraft auction data from the Blizzard API and
exports it as JSON. The repository also contains a FastAPI health endpoint and
SQLAlchemy models backed by PostgreSQL/TimescaleDB.

## Blizzard credentials

Create `.env` in the repository root and set `BLIZZARD_CLIENT_ID` and
`BLIZZARD_CLIENT_SECRET` to your Blizzard API credentials. This file is
ignored by Git and excluded from the Docker build context. The local Python
client loads it automatically; Docker Compose passes it to the `wowberg`
service. Existing environment variables take precedence for local runs.

Credentials previously present in source and Git history should be rotated;
removing them from the current files does not revoke them.

## Run with Docker Compose

Docker Compose builds a Python 3.13 image and starts the `api`, `wowberg`, and
`db` services:

```powershell
docker compose up --build
```

The API health endpoint is available at `http://localhost:8000/health`. The
`wowberg` service writes auction exports to `export_json/` and log files to
`logs/`. Database data is stored in the `wowberg-db-data` Docker volume.

This Compose configuration is for development: it uses local bind mounts,
reload settings, and development database credentials.

## Local Python environment

Python 3.11 or newer is required. To create a new Windows virtual environment
and install the project in editable mode:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Select `.venv\Scripts\python.exe` in a local VS Code window. A container has
its own Python environment; rebuilding the Docker image installs dependencies
from `pyproject.toml` separately.

For local execution, create the `logs` and `export_json` directories and
provide a PostgreSQL database using the `DB_*` environment variables. The
defaults are defined in [database.py](./src/wowberg/schema/database.py).

The dependency installation script recreates the target environment by default.
Its `--no-overwrite` option fails if that environment already exists.

## Auction updates and logging

The background service currently fetches auctions for the US Ursin realm. It
runs the scheduled task, then waits 10 minutes before running it again. A
successful fetch exports JSON using the UTC fetch time in the filename. A
`304 Not Modified` response retains and exports the in-memory cached payload.

The Compose `wowberg` service sets `LOG_CONFIG_PATH` to
`/app/logging_config.yaml`. For local execution, set `LOG_CONFIG_PATH` to the
repository's `logging_config.yaml` and run from the repository root so its
relative log and export paths resolve correctly.
