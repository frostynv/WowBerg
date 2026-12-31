# Auction data reference

## Why WowBerg stores auction observations

The Blizzard auction API provides current listings but does not say why a
listing disappeared. It may have completed or been cancelled, so disappearance
alone is not proof of a sale. WowBerg retains observations to estimate the
probability of completion later and use likely completed auctions in pricing
analysis.

## From the API to a database write

The [worker](../src/wowberg/run.py) creates missing tables on startup and
immediately runs `update_auction_data` followed by `persist_auction_data`.
It waits 10 minutes after both tasks finish before starting the next pass.

The [auction service](../src/wowberg/services/auction.py)
holds one connected realm's response, realm ID and `Last-Modified` header in
memory. The worker tracks whether that snapshot is pending persistence.

| Event | Cached snapshot and export | Pending database write |
| --- | --- | --- |
| First request or no cached header | Skip the freshness probe and request the full snapshot. | Depends on the update below. |
| Freshness probe returns `304` | Skip the update and export the cached response again. | No new write. An earlier pending write remains pending. |
| Update returns `200` | Replace the snapshot and export it. | Mark the snapshot pending. |
| Update itself returns `304` after a non-`304` probe | Retain and export the cached response. | The worker still marks it pending because the update completed normally. |

The probe and the update are separate requests. Both can send
`If-Modified-Since`. The worker sets `data_modified` after the update call,
not by inspecting the update's HTTP status. Consequently a cached response
can be written again in the last case.

Persistence reads `data_realm` and `data["auctions"]` directly from the service,
not from disk. An export error does not cancel a pending write. The worker
clears the flag only after the store returns successfully. If a write fails,
the next pass can retry the in-memory data, but a newer snapshot can replace
it first. There is no durable queue or replay on restart.

## Listing identity and lifecycle

The [repository](../src/wowberg/schema/database.py) validates and maps the
listings before opening a transaction. It upserts batches of up to 500 rows
in one transaction into the [auctions table](../src/wowberg/schema/auction.py).
An empty snapshot writes nothing.

- **First observation:** insert `(connected_realm_id, auction_id)` with
  `created_on` and `last_seen` set to the same UTC observation time.
- **Same key observed again:** preserve `created_on`, refresh listing fields
  and `last_seen`, set `is_active` to true and clear `prob_is_sold`.
- **Absent from a snapshot:** leave the existing row untouched. The worker
  does not mark listings inactive or compute a sale probability.

The observation time comes from the persistence task, not the export filename
or Blizzard's header. The table keeps one row per listing, not a price history
for every poll. Classifying missing listings is planned for a separate
asynchronous analysis step.

## Stored fields

### Listing fields

| Field | Meaning |
| --- | --- |
| `auction_id` | Blizzard listing ID, scoped by `connected_realm_id`. |
| `connected_realm_id` | Realm scope for the listing identity. |
| `buyout` | Listing buyout price in copper; nullable in storage. |
| `bid` | Optional bid price in copper, present in some exported listings. |
| `quantity` | Number of items in the listing. |
| `time_left` | Optional categorical remaining duration. |

### Item fields

| Field | Meaning |
| --- | --- |
| `item_id` | Base item ID from Blizzard's item database. |
| `modifiers` | Optional list of `{type, value}` integer pairs. |
| `context` | Optional integer describing item acquisition context. |
| `bonus_lists` | Optional list of integer bonus IDs. |

### Optional battle-pet fields

`pet_breed_id`, `pet_level`, `pet_quality_id`, and `pet_species_id` are stored
when Blizzard includes them.

### WowBerg observation fields

| Field | Meaning |
| --- | --- |
| `created_on` | Time WowBerg first observed this listing. |
| `last_seen` | Observation time of the most recent upsert for the listing. |
| `is_active` | True on insert or refresh; not yet cleared for missing listings. |
| `prob_is_sold` | Nullable probability estimate, to be computed by later analysis. |

Only the JSON exports contain the full response. The database stores the
selected columns above, not the original listing objects or response metadata.
See the [development guide](./development.md) for setup, output paths and shutdown behavior.
