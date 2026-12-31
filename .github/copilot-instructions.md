# WowBerg working agreement

## Before editing

- Read the relevant [README](../README.md) section, topic docs and current
  working changes. Use `src/`, not generated copies in `build/` or `dist/`.
- Trace the affected entry point through the implementation to its callers
  and consumers. Check signatures, state ownership, failure paths, configuration
  and existing tests. Read tests for context; running them requires approval.
- Search for an existing property, constant, helper or service before adding
  one. Reuse the owner of the data instead of copying it into a second cache,
  alias, flag or wrapper that adds no behavior.

## Preserve contracts

- Make the smallest change that satisfies the request. Preserve return types,
  side effects and error semantics. A `-> None` command stays a command:
  do not return a payload, status or sentinel. Keep value-returning queries intact.
- Validate external input where it becomes trusted. Handle a legitimate
  optional result where the caller must decide what to do. Do not repeat the
  same null, type or validity check downstream.
- Catch a specific failure only where it can be translated, recovered from or
  reported. Otherwise let it propagate. Do not log and rethrow at every layer,
  silently swallow errors or invent fallback values.
- For a new boundary, define its contract first, keep dependencies inward and
  inject external systems. Follow the [architecture guide](./instructions/wowberg-architecture.instructions.md).
  Do not create catch-all `utils.py` or `helpers.py` files.

## Test approval

Before writing, modifying, deleting or running tests, propose the specific
cases, why they matter, the files or command involved and any side effects.
**Wait for explicit approval.** A feature request is not permission to test.
This includes existing suites and one-off test scripts. Stay within the
approved scope; ask again before expanding it. Report what ran, the result
and what remains unverified. Never present code inspection as a passing test.

## Documentation

Keep code-level contracts in docstrings. Put setup and the system overview in
the [README](../README.md) and detailed behavior in [docs](../docs/). Keep
change summaries in chat unless the user requests a written artifact.
