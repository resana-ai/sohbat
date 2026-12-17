"""JSON Schema of every event this product publishes (``contracts/events/``, attached to releases).

Each entry maps a CloudEvents ``type`` to the Pydantic model of its ``data``. Payloads carry ids,
statuses and times only: never a name, a phone number, a score, a quote or a transcript (spec §9
"محتوای رویدادها"). A consumer fetches details through the API with its own permissions, so a
score can never travel over Kafka. ``extra="forbid"`` makes adding a field a conscious act.

    python -m sohbat_api.events.catalog contracts/events
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PracticeCompleted(EventData):
    """A practice session finished (Jooya reads it with the user's grant; analytics)."""

    session_id: str
    user_id: str
    template_id: str | None = None
    language: Literal["fa", "en"]
    mode: Literal["voice", "audio_low", "text", "async"]
    duration_sec: int
    competency_ids: list[str]


class SessionCompleted(EventData):
    """An interview session ended (Kadr and Niroo move the candidate's stage)."""

    session_id: str
    tenant_id: str
    type: Literal["ai_interview", "live"]
    interview_id: str | None = None
    invitation_id: str | None = None
    external_ref: str | None = None
    mode: Literal["voice", "audio_low", "text", "async"]
    completion: Literal["full", "partial"]
    ended_at: datetime


class ReportReady(EventData):
    """A report can be read through the API; it carries no score and never a decision."""

    report_id: str
    session_id: str
    tenant_id: str
    external_ref: str | None = None
    rubric_version: str
    needs_human_review: Literal[True] = True
    report_url: str


class InvitationStatusChanged(EventData):
    """An invitation moved: Kadr and Niroo update the stage and chase unanswered invitations."""

    invitation_id: str
    interview_id: str
    tenant_id: str
    external_ref: str | None = None
    status: Literal["opened", "started", "expired", "withdrawn", "revoked", "alternative_requested"]
    changed_at: datetime


EVENTS: dict[str, type[EventData]] = {
    "sohbat.practice.completed": PracticeCompleted,
    "sohbat.session.completed": SessionCompleted,
    "sohbat.report.ready": ReportReady,
    "sohbat.invitation.status_changed": InvitationStatusChanged,
}
PARTITION_KEYS: dict[str, str] = {
    "sohbat.practice.completed": "user_id",
    "sohbat.session.completed": "session_id",
    "sohbat.report.ready": "session_id",
    "sohbat.invitation.status_changed": "invitation_id",
}


EXAMPLES: dict[str, dict[str, Any]] = {
    "sohbat.practice.completed": {
        "tenantid": "usr_06H887GB9SV23BNM927BEMXAXG",
        "subject": "usr_06H887GB9SV23BNM927BEMXAXG",
        "data": {
            "session_id": "ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
            "user_id": "usr_06H887GB9SV23BNM927BEMXAXG",
            "template_id": "tpl_customer_support",
            "language": "en",
            "mode": "text",
            "duration_sec": 612,
            "competency_ids": ["cmp_customer_problem_solving", "cmp_ownership"],
        },
    },
    "sohbat.session.completed": {
        "tenantid": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
        "subject": "ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
        "data": {
            "session_id": "ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
            "tenant_id": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
            "type": "ai_interview",
            "interview_id": "int_06H88PZK35TP9AB6MD9K6532MC",
            "invitation_id": "sinv_06H88Q0AAAAAAAAAAAAAAAAAAA",
            "external_ref": "kadr:app_demo1",
            "mode": "text",
            "completion": "full",
            "ended_at": "2026-12-17T14:30:00Z",
        },
    },
    "sohbat.report.ready": {
        "tenantid": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
        "subject": "ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
        "data": {
            "report_id": "rep_06H88QPPPPPPPPPPPPPPPPPPPP",
            "session_id": "ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
            "tenant_id": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
            "external_ref": "kadr:app_demo1",
            "rubric_version": "sha256:bdddeeb4739c.r0",
            "needs_human_review": True,
            "report_url": "http://sohbat.localhost:3800/org/sessions/ses_06H88QNK6XR3F5FWDC6K0HM0Q0",
        },
    },
    "sohbat.invitation.status_changed": {
        "tenantid": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
        "subject": "sinv_06H88Q0AAAAAAAAAAAAAAAAAAA",
        "data": {
            "invitation_id": "sinv_06H88Q0AAAAAAAAAAAAAAAAAAA",
            "interview_id": "int_06H88PZK35TP9AB6MD9K6532MC",
            "tenant_id": "org_06H887JC6XSD1FSMZQ6DEA9HM8",
            "external_ref": "kadr:app_demo1",
            "status": "opened",
            "changed_at": "2026-12-17T14:20:00Z",
        },
    },
}
ENVELOPE = "https://core.resana.ai/contracts/events/cloudevent.json"


def schema_for(event_type: str, model: type[EventData]) -> dict[str, Any]:
    """The contract of a whole CloudEvent in Resana Core's convention (docs/contract.md, "Event
    contracts"): Core's envelope by reference, ``type`` pinned, ``data`` described, ids only."""
    data = model.model_json_schema()
    defs = data.pop("$defs", {})
    data.pop("title", None)
    description = (data.pop("description", None) or (model.__doc__ or "")).strip()
    schema: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://sohbat.resana.ai/contracts/events/{event_type}.json",
        "title": event_type,
        "description": description,
        "allOf": [{"$ref": ENVELOPE}],
        "properties": {"type": {"const": event_type}, "data": data},
    }
    if defs:
        schema["$defs"] = defs
    example = EXAMPLES[event_type]
    schema["examples"] = [
        {
            "specversion": "1.0",
            "id": "evt_06H88QNK6XR3F5FWDC6K0HM0Q0",
            "source": "http://sohbat.localhost:3800",
            "type": event_type,
            "time": "2026-12-17T14:30:00Z",
            "datacontenttype": "application/json",
            **example,
        }
    ]
    return schema


def main(out_dir: str = "contracts/events") -> None:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob("*.json"):
        if stale.stem not in EVENTS:
            stale.unlink()
    (target / "consumed").mkdir(exist_ok=True)
    for event_type, model in sorted(EVENTS.items()):
        schema = json.dumps(schema_for(event_type, model), indent=2, ensure_ascii=False)
        (target / f"{event_type}.json").write_text(schema + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
