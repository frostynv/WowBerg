# WowBerg

WowBerg collects World of Warcraft auction listings for **Ursin (US)**. Use
the JSON snapshots to compare asking prices over time, or query PostgreSQL
to see when a listing first and last appeared. A listing that disappears
may have sold or been cancelled.

## Quick start

You'll need Docker with Compose and Blizzard API credentials.

1. Create `.env` in the repository root with your credentials:

   ```dotenv
   BLIZZARD_CLIENT_ID=<your-client-id>
   BLIZZARD_CLIENT_SECRET=<your-client-secret>
   ```

2. From the same directory, start the database, worker and API:

   ```sh
   docker compose up -d --build
   ```

3. Open [the health endpoint](http://localhost:8000/health) to check the API.
   Run `docker compose logs wowberg` to check the worker separately.
4. Open the newest snapshot in `export_json/` for the full listings, or query
   the `auctions` table for individual listings and their observation times.

The worker starts immediately and waits 10 minutes between runs. Stop the
stack with `docker compose down`. The database volume and JSON exports remain.

## API endpoints

WowBerg exposes one health check. It checks only the API, not the worker or
database. FastAPI generates the documentation and schema.

| Endpoint | Response |
| --- | --- |
| [GET /health](http://localhost:8000/health) | `{"status":"ok"}` |
| [GET /docs](http://localhost:8000/docs) | Interactive API documentation (Swagger UI) |
| [GET /redoc](http://localhost:8000/redoc) | API reference (ReDoc) |
| [GET /openapi.json](http://localhost:8000/openapi.json) | OpenAPI schema |

## Project structure

| Path | Responsibility |
| --- | --- |
| [src/wowberg/run.py](./src/wowberg/run.py) | Schedules auction collection, JSON exports and database writes |
| [src/wowberg/services/](./src/wowberg/services/) | Resolves realms and fetches auction snapshots from Blizzard |
| [src/wowberg/schema/](./src/wowberg/schema/) | Defines SQLAlchemy models and stores listings in PostgreSQL |
| [src/api/](./src/api/) | Serves the FastAPI application independently of the worker |

## Documentation

- [Development guide](./docs/development.md) - Windows setup, configuration, logs and troubleshooting.
- [Auction data reference](./docs/auction-data.md) - Snapshot freshness, stored fields and listing lifecycle.
