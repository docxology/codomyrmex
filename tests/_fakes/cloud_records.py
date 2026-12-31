"""In-memory resource storage shared by the OpenStack service fixtures."""

from __future__ import annotations

from itertools import count
from types import SimpleNamespace


class FakeService:
    """Index resources by type and ID, with exact-match filters and offline errors.

    Resource values have only the attributes explicitly supplied at creation.
    Missing lookups return None. Mutations of missing items raise KeyError.
    """

    def __init__(self, account):
        self.account = account
        self.online = True
        self._ids = count(1)
        self._tables: dict[str, dict[str, SimpleNamespace]] = {}
        self.quotas: dict[str, SimpleNamespace] = {}

    def _check(self):
        if self.account.closed or not self.online:
            raise ConnectionError("Service unavailable")

    def _table(self, kind: str) -> dict[str, SimpleNamespace]:
        self._check()
        return self._tables.setdefault(kind, {})

    def add(self, kind: str, **fields) -> SimpleNamespace:
        key = f"{kind}-{next(self._ids)}"
        item = SimpleNamespace(id=key, **fields)
        self._table(kind)[key] = item
        return item

    def select(self, kind: str, **filters) -> list[SimpleNamespace]:
        return [
            item
            for item in self._table(kind).values()
            if all(getattr(item, key) == value for key, value in filters.items())
        ]

    def lookup(self, kind: str, key: str) -> SimpleNamespace | None:
        table = self._table(kind)
        return table.get(key) or next(
            (item for item in table.values() if getattr(item, "name", None) == key),
            None,
        )

    def update(self, kind: str, key: str, **fields) -> SimpleNamespace:
        item = self._table(kind)[key]
        vars(item).update(fields)
        return item

    def remove(self, kind: str, key: str) -> SimpleNamespace:
        return self._table(kind).pop(key)

    def quota(self, project_id: str) -> SimpleNamespace:
        self._check()
        return self.quotas[project_id]
