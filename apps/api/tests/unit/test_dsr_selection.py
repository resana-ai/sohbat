"""Data-subject requests must be answerable and directed to this product before any effect."""

from typing import Any

import pytest

from sohbat_api.events.handlers import on_dsr_requested
from sohbat_api.platform.http import valid_identifier


def test_current_and_legacy_request_identifiers() -> None:
    for ref in ("dsrr_test", "dsr_1", "legacy:2026-12.4"):
        assert valid_identifier(ref)


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["access", "delete"])
@pytest.mark.parametrize(
    ("ref", "products"),
    [
        (None, ["sohbat"]),
        (12, ["sohbat"]),
        ("", ["sohbat"]),
        ("..", ["sohbat"]),
        ("part/other", ["sohbat"]),
        ("query?x", ["sohbat"]),
        ("ref#field", ["sohbat"]),
        ("a%20b", ["sohbat"]),
        ("dsrr_test", []),
        ("dsrr_test", ["unrelated"]),
        ("dsrr_test", "sohbat"),
        ("dsrr_test", None),
    ],
)
async def test_skips_unaddressed_or_unreportable_request_before_any_work(
    kind: str, ref: object, products: object
) -> None:
    # Deliberately no database or service adapter. Touching either must fail this check.
    unused: Any = object()
    data = {
        "dsr_id": ref,
        "kind": kind,
        "products": products,
        "subject": {"user_id": "usr_demo", "emails": ["demo@example.test"]},
    }
    await on_dsr_requested(unused, unused, {"type": "core.dsr.requested", "data": data})
