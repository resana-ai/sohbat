"""Startup must retry a partial prompt registration."""

import pytest

from sohbat_api import core_registration
from sohbat_api.settings import Settings


@pytest.mark.anyio
async def test_partial_registration_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    counts = iter([7, 8])

    async def register(settings: Settings) -> int:
        return next(counts)

    monkeypatch.setattr(core_registration, "register_prompts", register)
    assert await core_registration.register_until_done(
        Settings(core_register=False), attempts=2, delay=0
    )
    assert next(counts, None) is None
