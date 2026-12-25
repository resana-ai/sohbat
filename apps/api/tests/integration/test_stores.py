"""The real stores behind the ports: Valkey for the session bus, S3 for audio and files."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis

from sohbat_api.services.blob import S3BlobStore, ensure_bucket
from sohbat_api.settings import Settings
from sohbat_common.bus import RedisBus

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
async def bus(valkey_url: str) -> AsyncIterator[RedisBus]:
    redis = Redis.from_url(valkey_url)
    await redis.flushall()
    yield RedisBus(redis)
    await redis.aclose()


async def test_events_are_read_with_a_cursor_in_order(bus: RedisBus) -> None:
    first = await bus.push("ses_1", "out", {"type": "say", "text": "one"})
    second = await bus.push("ses_1", "out", {"type": "say", "text": "two"})
    rows = await bus.read("ses_1", "out")
    assert [e["text"] for _, e in rows] == ["one", "two"]
    after_first = await bus.read("ses_1", "out", after=first)
    assert [e["text"] for _, e in after_first] == ["two"]
    assert await bus.last_id("ses_1", "out") == second
    assert await bus.last_id("ses_nothing", "out") == "0-0"


async def test_a_blocking_read_wakes_when_something_arrives(bus: RedisBus) -> None:
    async def later() -> None:
        await asyncio.sleep(0.2)
        await bus.push("ses_2", "in", {"t": "answer", "text": "hello"})

    writer = asyncio.create_task(later())
    rows = await bus.read("ses_2", "in", block_ms=3000)
    await writer
    assert rows
    assert rows[0][1]["text"] == "hello"
    assert await bus.read("ses_2", "in", after=rows[-1][0], block_ms=200) == []


async def test_state_and_heartbeats(bus: RedisBus) -> None:
    await bus.set_state("ses_3", {"engine": {"phase": "ask"}})
    assert await bus.get_state("ses_3") == {"engine": {"phase": "ask"}}
    assert await bus.get_state("ses_missing") is None
    assert not await bus.alive("ses_3", "room")
    await bus.heartbeat("ses_3", "room", ttl=1)
    assert await bus.alive("ses_3", "room")
    await asyncio.sleep(1.2)
    assert not await bus.alive("ses_3", "room")
    await bus.drop("ses_3")
    assert await bus.get_state("ses_3") is None


async def test_waiting_sessions_are_shared_between_workers_and_not_lost(bus: RedisBus) -> None:
    await bus.enqueue("ses_a")
    await bus.enqueue("ses_b")
    assert await bus.depth() == 2
    one = await bus.claim("worker-1", block_ms=200)
    two = await bus.claim("worker-2", block_ms=200)
    assert one
    assert two
    assert {one.split("|")[0], two.split("|")[0]} == {"ses_a", "ses_b"}
    assert await bus.claim("worker-3", block_ms=100) is None
    await bus.ack(one)
    assert await bus.depth() == 1
    # worker-2 dies holding its session: after the reclaim time another worker takes it over
    taken = await bus.claim("worker-3", block_ms=100, reclaim_after_ms=1)
    assert taken is not None
    assert taken.split("|")[0] == two.split("|")[0]


async def test_the_s3_store_keeps_deletes_and_signs_playback_links(
    minio_settings: dict[str, str],
) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://u:p@localhost/x",
        oidc_issuer="http://core.test",
        oidc_jwks_url="http://core.test/jwks",
        secret_key="k" * 40,
        s3_endpoint=minio_settings["endpoint"],
        s3_access_key=minio_settings["access_key"],
        s3_secret_key=minio_settings["secret_key"],
        s3_bucket="sohbat-test",
        s3_server_side_encryption="",
    )
    await ensure_bucket(settings)
    store = S3BlobStore(settings)
    await store.put("org_1/ses_1/a.ogg", b"OggS-one", "audio/ogg")
    await store.put("org_1/ses_1/b.ogg", b"OggS-two", "audio/ogg")
    assert await store.get("org_1/ses_1/a.ogg") == b"OggS-one"
    assert await store.exists("org_1/ses_1/b.ogg")
    assert not await store.exists("org_1/nothing")
    assert await store.count_prefix("org_1/ses_1/") == 2
    url = await store.url("org_1/ses_1/a.ogg", seconds=300, start_s=12.5)
    assert "X-Amz-Expires=300" in url
    assert url.endswith("#t=12.5")
    assert "inline" in url
    await store.delete("org_1/ses_1/a.ogg")
    assert await store.delete_prefix("org_1/ses_1/") == 1
    assert await store.count_prefix("org_1/") == 0
