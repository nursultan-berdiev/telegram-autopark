"""Права по разделам в боте: роль и разделы приходят из core-api (/me)."""
from __future__ import annotations

from types import SimpleNamespace

from app.filters import HasPerm
from app.middlewares.role import Role, RoleMiddleware


class _Api:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    async def me(self, user_id):
        self.calls += 1
        return self.payload


async def test_middleware_passes_permissions_and_caches_them():
    api = _Api({"role": "admin", "permissions": ["fines", "engine"], "is_owner": False})
    mw = RoleMiddleware(api)
    seen = {}

    async def handler(event, data):
        seen.update(data)

    for _ in range(2):
        await mw(handler, object(), {"event_from_user": SimpleNamespace(id=5005)})
    assert seen["role"] is Role.admin and seen["perms"] == frozenset({"fines", "engine"})
    assert api.calls == 1  # кэш


async def test_has_perm_filter():
    assert await HasPerm("engine")(object(), role=Role.admin, perms=frozenset({"engine"})) is True
    assert await HasPerm("engine")(object(), role=Role.admin, perms=frozenset({"cars"})) is False
    assert await HasPerm("engine")(object(), role=Role.driver, perms=frozenset({"engine"})) is False
