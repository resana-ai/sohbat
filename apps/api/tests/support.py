"""Helpers shared by the API tests: an in-process conductor and a few call shortcuts."""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
from typing import Any

import anyio
from httpx import AsyncClient

from sohbat_common.bus import Bus
from sohbat_conductor.api import ApiError
from sohbat_conductor.session import SessionRunner
from sohbat_conductor.settings import Settings as ConductorSettings


def key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


class AsgiApi:
    """The conductor's :class:`~sohbat_conductor.api.ApiClient`, talking to the app in-process."""

    def __init__(self, http: AsyncClient) -> None:
        self.http = http
        self.headers = {"X-Test-As": "conductor"}

    async def _call(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        headers = (
            {**self.headers, "Idempotency-Key": str(uuid.uuid4())}
            if method != "GET"
            else self.headers
        )
        response = await self.http.request(
            method, f"/internal/v1/sessions/{path}", headers=headers, **kw
        )
        if response.status_code >= 400:
            raise ApiError(response.status_code, response.text)
        return dict(response.json() or {})

    async def config(self, session_id: str) -> dict[str, Any]:
        return await self._call("GET", f"{session_id}/config")

    async def turns(
        self,
        session_id: str,
        segments: list[dict[str, Any]],
        question_index: int | None,
        *,
        live: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"segments": segments}
        if question_index is not None:
            body["question_index"] = question_index
        if live:
            body["status"] = "live"
        return await self._call("POST", f"{session_id}/turns", json=body)

    async def status(self, session_id: str, status: str) -> dict[str, Any]:
        return await self._call("POST", f"{session_id}/status", json={"status": status})

    async def complete(
        self, session_id: str, completion: str, reason: str | None = None
    ) -> dict[str, Any]:
        return await self._call(
            "POST", f"{session_id}/complete", json={"completion": completion, "reason": reason}
        )

    async def void(self, session_id: str, reason: str) -> dict[str, Any]:
        return await self._call("POST", f"{session_id}/void", json={"reason": reason})

    async def aclose(self) -> None:
        return None


@contextlib.asynccontextmanager
async def conductor(http: AsyncClient, bus: Bus, session_id: str) -> AsyncIterator[SessionRunner]:
    """Run the interviewer for one session in the background while the test plays the candidate."""
    settings = ConductorSettings(ai_enabled=False, probe_selector="rules")
    runner = SessionRunner(session_id, api=AsgiApi(http), bus=bus, ai=None, settings=settings)
    task = asyncio.create_task(runner.run())
    try:
        yield runner
    finally:
        if not task.done():  # a finished interview needs a moment to report its end
            with contextlib.suppress(asyncio.CancelledError, Exception, TimeoutError):
                await asyncio.wait_for(asyncio.shield(task), 4)
        if not task.done():
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task


class Candidate:
    """A candidate's browser: opens the link, consents, joins and answers through the room API."""

    def __init__(self, http: AsyncClient, token: str) -> None:
        self.http, self.token = http, token
        self.session_id = ""
        self.cursor = "0-0"
        self.auth: dict[str, str] = {}

    async def open(self) -> dict[str, Any]:
        return await ok(await self.http.get(f"/v1/room/{self.token}"))

    async def consent(self, *, recording: bool = False, model_improvement: bool = False) -> Any:
        return await self.http.post(
            f"/v1/room/{self.token}/consents",
            json={
                "ai_disclosure": True,
                "recording": recording,
                "model_improvement": model_improvement,
            },
        )

    async def join(self, mode: str = "text", device: str = "dev-a") -> dict[str, Any]:
        response = await self.http.post(
            f"/v1/room/{self.token}/join", json={"mode": mode, "device_id": device}
        )
        joined = await ok(response)
        self.session_id = joined["session_id"]
        self.auth = {"Authorization": f"Bearer {joined['session_token']}"}
        return joined

    async def events(self, wait: int = 3) -> list[dict[str, Any]]:
        got = await ok(
            await self.http.get(
                f"/v1/sessions/{self.session_id}/events",
                params={"after": self.cursor, "wait": wait},
                headers=self.auth,
            )
        )
        self.cursor = got["cursor"]
        return list(got["events"])

    async def until(self, role: str, within: float = 15.0) -> list[dict[str, Any]]:
        """Collect interviewer events until one with ``role`` (or type ``end``) arrives."""
        seen: list[dict[str, Any]] = []
        with anyio.fail_after(within):
            while not any(e.get("role") == role or e.get("type") == role for e in seen):
                seen += await self.events(wait=2)
        return seen

    async def answer(self, text: str, kind: str = "answer") -> Any:
        return await self.http.post(
            f"/v1/sessions/{self.session_id}/text-turns",
            json={"kind": kind, "text": text},
            headers=self.auth,
        )

    async def end(self) -> Any:
        return await self.http.post(
            f"/v1/sessions/{self.session_id}/end", json={"reason": "stop"}, headers=self.auth
        )


ANSWERS = [
    "When an order was two days late I was responsible for finding out why. I checked the panel, "
    "called the warehouse and told the customer what happened. As a result the order shipped the "
    "same day and complaints dropped by 20 percent.",
    "An angry customer once shouted at me on the phone. My task was to calm them and fix the "
    "problem. I let them finish, said I understood, and offered a refund. In the end they stayed "
    "with us and thanked me.",
    "I would write: we are checking your order and I will update you today. Then I check the order "
    "status and write again with the result.",
    "I made a mistake with a refund once. I told my lead the same day and fixed it, and now I check "
    "the amount twice before I send it.",
    "I take ownership of the whole case until it is closed, I keep notes for the next person and "
    "I follow up with the customer the next day.",
]


async def published_round(
    client: AsyncClient,
    *,
    role: str = "customer_support",
    title: str = "Support round",
    public_link: bool = False,
    alt_contact: str | None = "hr@example.test",
    language: str = "en",
) -> dict[str, str]:
    """A kit from a role template, published, and an open interview round on it."""
    kit = await ok(
        await client.post(
            "/v1/kits",
            json={"title": f"{title} kit", "template_id": role, "language": language},
            headers=key(),
        ),
        201,
    )
    published = await ok(await client.post(f"/v1/kits/{kit['id']}/publish", headers=key()))
    interview = await ok(
        await client.post(
            "/v1/interviews",
            json={
                "kit_id": kit["id"],
                "title": title,
                "public_link": public_link,
                "alt_path_contact": alt_contact,
                "company_name": "شرکت آزمایشی",
            },
            headers=key(),
        ),
        201,
    )
    return {
        "kit_id": kit["id"],
        "kit_version_id": published["version"]["id"],
        "interview_id": interview["id"],
    }


async def invite(
    client: AsyncClient,
    interview_id: str,
    name: str = "Mehdi Rezaei",
    *,
    email: str | None = "mehdi@example.test",
    phone: str | None = None,
    external_ref: str | None = None,
    channel: str = "email",
) -> dict[str, Any]:
    candidate: dict[str, Any] = {"name": name}
    if email:
        candidate["email"] = email
    if phone:
        candidate["phone"] = phone
    if external_ref:
        candidate["external_ref"] = external_ref
    return dict(
        await ok(
            await client.post(
                f"/v1/interviews/{interview_id}/invitations",
                json={"channel": channel, "candidates": [candidate]},
                headers=key(),
            ),
            201,
        )
    )


def link_token(platform: Any, to: str | None = None) -> str:
    """The invitation token a candidate got in the last message (to ``to``, when given)."""
    import re

    for message in reversed(platform.sent):
        if to and message["to"] != to:
            continue
        found = re.search(r"/r/((?:iv|pl|pr)_[\w-]+)", message["text"])
        if found:
            return found.group(1)
    raise AssertionError("no invitation link was sent")


async def take_interview(
    anon: AsyncClient,
    bus: Bus,
    token: str,
    *,
    answers: list[str] | None = None,
    mode: str = "text",
    recording: bool = False,
    model_improvement: bool = False,
    device: str = "dev-a",
) -> Candidate:
    """A candidate opens the link, consents, joins and answers everything; the interviewer is the
    real conductor engine running in this process."""
    candidate = Candidate(anon, token)
    await candidate.open()
    await ok(await candidate.consent(recording=recording, model_improvement=model_improvement))
    await candidate.join(mode=mode, device=device)
    pool = list(answers or ANSWERS)
    async with conductor(anon, bus, candidate.session_id):
        await candidate.until("question")
        for i in range(40):
            got = await candidate.answer(pool[i % len(pool)])
            assert got.status_code == 202, got.text
            events = await candidate.events(wait=3)
            if any(e.get("type") == "end" or e.get("role") == "closing" for e in events):
                break
        else:
            await candidate.end()
    return candidate


def validate_event(event: dict[str, Any]) -> None:
    """Check a published CloudEvent against its contract in ``contracts/events`` (Core's convention)."""
    import json
    from pathlib import Path

    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource

    root = Path(__file__).resolve().parents[3]
    envelope = json.loads((Path(__file__).parent / "data" / "cloudevent.json").read_text())
    schema = json.loads((root / "contracts" / "events" / f"{event['type']}.json").read_text())
    registry: Registry = Registry().with_resource(envelope["$id"], Resource.from_contents(envelope))
    Draft202012Validator(
        schema, registry=registry, format_checker=Draft202012Validator.FORMAT_CHECKER
    ).validate(event)
