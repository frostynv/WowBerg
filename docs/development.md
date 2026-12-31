# Development guide

For the full stack, start with the [Docker Compose quick start](../README.md#quick-start).
To work on just the API or worker, run Python locally as described below.

## Local setup on Windows

Use Python 3.11 or newer. From the repository root in PowerShell, create a
virtual environment and install the [project](../pyproject.toml) in editable mode:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Select `.venv\Scripts\python.exe` in VS Code. Containers install their own
dependencies. The alternative [installation script](../scripts/install_dependencies.py)
installs a wheel and **recreates the target environment by default**.
`--no-overwrite` refuses to replace an existing environment.

### API only

The API needs neither Blizzard credentials nor a database. Start Uvicorn and
open [Swagger UI](http://localhost:8000/docs):

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.run:app --reload --reload-dir .\src\api
```

### Auction worker

Configure Blizzard credentials as shown in the [quick start](../README.md#quick-start).
The [OAuth client](../src/wowberg/blizzard_oath_client.py) loads `.env` locally
without overriding existing environment variables. Compose passes the file to
the worker. Git and the Docker build context exclude `.env`. Rotate credentials
previously committed to Git; deleting them does not revoke them.

Start PostgreSQL first, for example with `docker compose up -d db`. Wait for
it to accept connections. The local defaults match Compose on `localhost:5432`.
For another database, set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and
`DB_PASSWORD` in the shell before starting Python. The
[database module](../src/wowberg/schema/database.py) reads them at import time,
before the OAuth client loads `.env`.

Run the worker from the repository root in a separate terminal:

```powershell
New-Item -ItemType Directory -Force -Path .\logs, .\export_json | Out-Null
$env:LOG_CONFIG_PATH = (Resolve-Path .\logging_config.yaml).Path
.\.venv\Scripts\python.exe -m wowberg.run
```

## Operations and troubleshooting

The [Compose configuration](../docker-compose.yml) uses a [Python 3.13 image](../Dockerfile),
bind mounts, API reload and development database credentials. The `db` service
runs TimescaleDB on PostgreSQL 16 and stores data in the `wowberg-db-data` volume.

- **No exports:** Check `docker compose logs wowberg`. If the worker exited
  before PostgreSQL was ready, run `docker compose up -d wowberg` once the
  database accepts connections. The API health check does not cover the worker.
- **Repeated data:** `export_json/us_ursin_<UTC timestamp>.json` uses the
  export time, not Blizzard's `Last-Modified` header. The worker can
  [export a cached snapshot](./auction-data.md#from-the-api-to-a-database-write).
- **Logs:** Compose sets `LOG_CONFIG_PATH` for the worker. The
  [logging configuration](../logging_config.yaml) sends worker messages to
  the console, Blizzard messages to `logs/blizzard.log` and SQL to
  `logs/sqlalchemy.log`. The console uses `America/New_York`; Windows may
  need the `tzdata` package if no time zone database is available.
- **Shutdown:** Ctrl+C or SIGTERM [signals the worker to stop](../src/wowberg/dockerizable.py).
  It does not wait for an active task to finish.

## Contributing with Copilot

In VS Code Chat, select **Copilot** as the session target. The
[workspace settings](../.vscode/settings.json) set
[Orchestrator](../.github/agents/orchestrator.agent.md) as the default for
new chats. If another agent is active, select **Orchestrator** in the
agent picker. Give it the desired behavior and any
constraints. For example: "Change the auction polling interval to 15 minutes
without changing when the first update runs."

For code changes, the Orchestrator coordinates three subagents in order:

1. [Fullstack Agent](../.github/agents/fullstack.agent.md) implements the change
   and updates inline documentation.
2. [Change Summary](../.github/agents/change-summary.agent.md) checks the diff
   against the request and fact-checks the implementation report. The
   Orchestrator routes defects back for correction and review.
3. [Project Documentation](../.github/agents/project-documentation.agent.md)
   checks the reviewed behavior against the final code and updates the relevant
   README or guide sections only if needed.

The Orchestrator handles questions and approvals and returns one combined
report. You can also ask for just a review, summary or documentation update.
Attach the diff if source control changes are not available in chat.

The [working agreement](../.github/copilot-instructions.md#test-approval)
requires Copilot to propose specific tests and wait for approval before
writing, changing, deleting or running them. The existing
[credential and realm tests](../tests/test_credentials_and_realm.py) and
[auction storage tests](../tests/test_auction_storage.py) use `unittest` with
mocked external services.
