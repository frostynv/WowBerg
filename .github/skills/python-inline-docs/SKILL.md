---
name: python-inline-docs
description: Use for Python docstrings, class contracts, method summaries and inline comments, not for the README or project guides.
---

# Python inline documentation

Read the implementation and callers first. Describe the actual behavior;
do not change a signature, add a return statement or introduce a variable to
fit a documentation example.

## Rules

- Use Google-style docstrings for modules, classes, and functions/methods.
- Give classes a short description, a `Contract:` section and a `Methods:` section.
- Group the class's functionalities and behavioral expectations into clearly named, indented subsections under Contract rather than separate top-level sections.
- Under `Methods:`, list the initializer and public methods with a hyphen and
  a one-line description of each responsibility.
- Document state changes for `-> None` commands. Omit `Returns:` for them.
  For queries, describe the returned value and when it can be absent.
- Add a short comment on the preceding line explaining why a new dependency is introduced.
- Place short usage comments on the preceding line for newly introduced module-level or function-local variables that are not self-evident.
- Minimize inline comments elsewhere. Do not apply these rules to project guides.

## Example: a command and its read-only property

```python
class SnapshotCache:
    """Retain the most recent snapshot in memory.

    Contract:
        Setup:
            - Start with an empty snapshot.
        Updates:
            - Replace the current snapshot and expose it through data.

    Methods:
    - __init__(self): initialize the empty cache.
    - update(self, payload): replace the cached snapshot.
    - data(self): expose the current snapshot.
    """

    def __init__(self) -> None:
        """Initialize the empty cache."""
        self._data: dict[str, object] = {}

    def update(self, payload: dict[str, object]) -> None:
        """Replace the cached snapshot.

        Args:
            payload: Snapshot to retain until the next update.
        """
        self._data = payload

    @property
    def data(self) -> dict[str, object]:
        """Expose the current snapshot.

        Returns:
            The cached payload, or an empty dictionary before the first update.
        """
        return self._data
```
