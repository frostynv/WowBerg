---
name: python-coding
description: Use when implementing or refactoring Python modules, scripts, type hints, packaging, CLI entry points or approved tests.
---

# Python implementation

- Follow the [working agreement](../../copilot-instructions.md), including test
  approval. For new boundaries, use [fullstack-coding](../fullstack-coding/SKILL.md).
- Read the annotated signature, base class or `Protocol` and actual callers
  together. Keep types precise. Do not widen a required parameter to `T | None`
  to justify a guard, or use `cast` to hide an unresolved optional value.
- Let `-> None` methods finish implicitly. Use a bare `return` only for a
  necessary early exit. Never assign or branch on a void call's result.
  Preserve meaningful `None` results for queries declared to return `T | None`.
- Prefer small, testable functions. For CLI scripts put `main()` after imports
  and constants, before supporting functions.
- Follow [python-inline-docs](../python-inline-docs/SKILL.md) for Google-style
  docstrings and comments. Do not change runtime behavior to match an example.