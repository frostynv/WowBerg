---
description: "Use for WowBerg backend, client and addon boundaries and auction data ownership."
applyTo: "src/**,tests/**"
---

# WowBerg architecture

## Current backend

- [FastAPI](../../src/api/run.py) handles HTTP health checks. The separate
  [worker](../../src/wowberg/run.py) wires dependencies, schedules tasks,
  exports JSON and coordinates persistence. Do not start ingestion from the API.
- [OAuth](../../src/wowberg/blizzard_oath_client.py) owns credentials and
  tokens. Reuse the [shared API interface and request builders](../../src/wowberg/services/blizzard_api.py).
  [Realm lookup](../../src/wowberg/services/realm.py) returns `str | None`;
  the worker decides whether to proceed. Do not parse the realm ID again.
- [AuctionDataService](../../src/wowberg/services/auction.py) owns the payload,
  realm and conditional request metadata. `is_modified()` answers a boolean
  question. `update_all_auctions()` mutates the service and returns no value.
  Read `data` and `data_realm` from that instance, not from a return value.
- The worker owns the pending-write flag. Persistence consumes the service's
  listings through `AuctionSnapshotStore`, not by reopening an export.
  [PostgresAuctionRepository](../../src/wowberg/schema/database.py) owns listing
  validation, mapping and transaction boundaries. Keep SQL out of the scheduler
  and follow the [auction data reference](../../docs/auction-data.md).

## Planned boundaries

- Keep future asynchronous analysis separate from ingestion and storage.
  Depend on contracts, not concrete HTTP or database adapters. Do not infer
  a completed sale from a listing's disappearance alone.
- Electron: keep caching and filesystem access in the main process, with typed
  IPC between it and the renderer.
- WoW addon: consume precomputed SavedVariables; do not move analysis in-game.

These are design constraints, not a request to scaffold missing components.
