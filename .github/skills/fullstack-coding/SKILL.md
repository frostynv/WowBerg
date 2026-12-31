---
name: fullstack-coding
description: Use for software design and implementation across modules, especially new boundaries, dependency flow and contract changes.
---

# Designing a change

Start with the [working agreement](../../copilot-instructions.md), including
the test approval rule.

1. Map the existing flow: who calls the operation, who owns the state, and
   who consumes it? Identify inputs, return type, side effects and errors.
   If the contract is unclear, ask a focused question before changing it.
2. Prefer extending the existing owner. Only introduce a new interface or
   protocol for a real boundary, and define it before implementing the adapter.
3. Keep core calculations independent of I/O. Services depend on contracts;
   adapters implement them. Wire concrete HTTP clients, database gateways and
   filesystem adapters at the entry point, not inside analysis code.
4. Keep retrieval separate from storage and analysis. Change only the affected
   path and its dependent callers. Do not add a second representation of data
   just to pass it between layers.
