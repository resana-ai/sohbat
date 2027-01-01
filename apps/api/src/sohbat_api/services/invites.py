"""Interview rounds and invitations: sending, reminding, extending, revoking, the public link."""

import csv
import io
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.domain import messages
from sohbat_api.domain.quiet_hours import defer_invitation
from sohbat_api.errors import Problem
from sohbat_api.models.interviews import Interview, Invitation, PublicLink
from sohbat_api.models.org import OrgSettings
from sohbat_api.platform import Platform
from sohbat_api.problems import not_found
from sohbat_api.services import metering, tokens
from sohbat_api.services.common import contact_hmac, dec, enc, now
from sohbat_api.services.events import audit, invitation_changed
from sohbat_api.settings import Settings
from sohbat_common.ids import new_id
from sohbat_common.phone import normalize_phone

log = structlog.get_logger()
CHANNELS = ("sms", "email", "telegram", "bale", "link")
FINAL = {"completed", "revoked", "expired", "withdrawn"}
MAX_ROWS = {"free": 100, "team": 500, "enterprise": 2000}


async def org_settings(session: AsyncSession, tenant_id: str) -> OrgSettings:
    row = await session.get(OrgSettings, tenant_id)
    if row is None:
        row = OrgSettings(
            tenant_id=tenant_id, allowed_modes=["voice", "audio_low", "text", "async"]
        )
        session.add(row)
        await session.flush()
    return row


def room_link(settings: Settings, token: str, language: str) -> str:
    prefix = "/en" if language == "en" else ""
    return f"{str(settings.room_url).rstrip('/')}{prefix}/r/{token}"


async def get_interview(
    session: AsyncSession, interview_id: str, *, lock: bool = False
) -> Interview:
    interview = await session.get(
        Interview, interview_id, with_for_update=lock, populate_existing=lock
    )
    if interview is None:
        raise not_found("Interview not found")
    return interview


async def create_interview_link(
    session: AsyncSession, interview: Interview, *, max_sessions: int = 500
) -> tuple[PublicLink, str]:
    token = tokens.new_link_token("pl")
    link = PublicLink(
        id=new_id("pln"),
        tenant_id=interview.tenant_id,
        interview_id=interview.id,
        token_hash=tokens.hash_link(token),
        token_enc=enc(interview.tenant_id, token) or "",
        max_sessions=max_sessions,
        used_count=0,
        status="active",
    )
    session.add(link)
    await session.flush()
    return link, token


async def active_link(session: AsyncSession, interview_id: str) -> PublicLink | None:
    return await session.scalar(
        select(PublicLink).where(
            PublicLink.interview_id == interview_id, PublicLink.status == "active"
        )
    )


async def rotate_link(session: AsyncSession, interview: Interview) -> tuple[PublicLink, str]:
    """A new public link; the old one stops opening, sessions already started are untouched."""
    old = await active_link(session, interview.id)
    max_sessions = 500
    if old is not None:
        old.status = "rotated"
        old.rotated_at = now()
        max_sessions = old.max_sessions
    return await create_interview_link(session, interview, max_sessions=max_sessions)


async def link_url(
    session: AsyncSession, settings: Settings, link: PublicLink | None, language: str
) -> str | None:
    if link is None:
        return None
    return room_link(settings, dec(link.tenant_id, link.token_enc), language)


def rows_limit(entitlements_plan: str, limit: int | None = None) -> int:
    if limit and limit > 0:
        return limit
    return MAX_ROWS.get(entitlements_plan, 100)


async def _send(
    platform: Platform,
    settings: Settings,
    inv: Invitation,
    interview: Interview,
    token: str,
    channel: str,
    phone: str | None,
    email: str | None,
    company: str,
) -> tuple[bool, str | None]:
    link = room_link(settings, token, interview.language)
    subject, body = messages.invitation(
        language=interview.language,
        company=company,
        title=interview.title,
        minutes=interview.duration_min,
        deadline=inv.expires_at,
        link=link,
    )
    to = email if channel == "email" else phone
    if not to:
        return False, "no-contact"
    try:
        await platform.send_message(
            channel=channel,
            to=to,
            text=body,
            subject=subject,
            org_id=inv.tenant_id,
            locale=interview.language,
            idempotency_key=f"sohbat:inv:{inv.id}:send",
            ref=f"sohbat:inv:{inv.id}",
        )
    except Problem as exc:
        return False, exc.slug
    return True, None


async def create_invitations(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    interview: Interview,
    candidates: list[dict[str, Any]],
    *,
    channel: str,
    deadline_days: int | None,
    created_by: str | None,
    source: str = "invite",
    row_limit: int = 500,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Invite one or many candidates. A person already active in the round is skipped (never
    invited twice); each outcome is reported per row."""
    if interview.status != "open":
        raise Problem(409, "interview-closed", "This interview round is closed")
    if channel not in CHANNELS:
        raise Problem(422, "validation-error", "Unknown channel")
    if len(candidates) > row_limit:
        raise Problem(402, "quota-exceeded", "Too many rows for this plan", limit=row_limit)
    await metering.ensure_can_invite(session, platform, interview.tenant_id)
    org = await org_settings(session, interview.tenant_id)
    company = interview.company_name or (await platform.org_profile(interview.tenant_id)).get(
        "name", ""
    )
    items: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    quiet = defer_invitation(now(), org.quiet_hours)
    for index, cand in enumerate(candidates):
        name = str(cand.get("name", "")).strip()
        phone = normalize_phone(str(cand["phone"])) if cand.get("phone") else None
        email = str(cand["email"]).strip().lower() if cand.get("email") else None
        if not name or not (phone or email):
            skipped.append(
                {
                    "row": index + 1,
                    "reason": "missing-name-or-contact",
                    "external_ref": cand.get("external_ref"),
                }
            )
            continue
        if channel in {"sms", "telegram", "bale"} and not phone:
            skipped.append(
                {
                    "row": index + 1,
                    "reason": "phone-required",
                    "external_ref": cand.get("external_ref"),
                }
            )
            continue
        if channel == "email" and not email:
            skipped.append(
                {
                    "row": index + 1,
                    "reason": "email-required",
                    "external_ref": cand.get("external_ref"),
                }
            )
            continue
        key = contact_hmac(interview.tenant_id, phone or email or "")
        token = tokens.new_link_token("iv")
        inv = Invitation(
            id=new_id("sinv"),
            tenant_id=interview.tenant_id,
            interview_id=interview.id,
            candidate_name_enc=enc(interview.tenant_id, name) or "",
            phone_enc=enc(interview.tenant_id, phone),
            email_enc=enc(interview.tenant_id, email),
            resana_user_id=cand.get("resana_user_id"),
            contact_hmac=key,
            external_ref=cand.get("external_ref"),
            token_hash=tokens.hash_link(token),
            token_enc=enc(interview.tenant_id, token),
            channel=channel,
            source=source,
            expires_at=now() + timedelta(days=deadline_days or interview.deadline_days),
            status="created",
            created_by=created_by,
            delivery=[],
        )
        try:
            async with session.begin_nested():
                session.add(inv)
                await session.flush()
        except IntegrityError:
            skipped.append(
                {"row": index + 1, "reason": "duplicate", "external_ref": cand.get("external_ref")}
            )
            continue
        outcome: dict[str, Any] = {
            "id": inv.id,
            "status": inv.status,
            "expires_at": inv.expires_at.isoformat(),
            "external_ref": inv.external_ref,
        }
        if "_row" in cand:
            outcome["csv_row"] = cand["_row"]
        if channel == "link":
            inv.status = "sent"
            outcome["link"] = room_link(settings, token, interview.language)
        elif quiet:
            inv.delivery = [{"at": now().isoformat(), "queued": "quiet_hours"}]
            inv.status = "created"
        else:
            ok, error = await _send(
                platform, settings, inv, interview, token, channel, phone, email, company
            )
            inv.delivery = [
                {
                    "at": now().isoformat(),
                    "channel": channel,
                    "ok": ok,
                    **({"error": error} if error else {}),
                }
            ]
            if ok:
                inv.status = "sent"
                inv.last_sent_at = now()
        outcome["status"] = inv.status
        items.append(outcome)
    audit(
        session,
        None,
        tenant_id=interview.tenant_id,
        actor=created_by or "system",
        action="invitations.created",
        target=interview.id,
        details={"count": len(items), "skipped": len(skipped), "channel": channel},
    )
    return items, skipped


def parse_csv(raw: bytes, *, row_limit: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """CSV rows (name, phone, email, external_ref) → candidates, with an error report per row."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Problem(422, "csv-invalid", "The CSV file must be UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text))
    headers = {h.strip().lower() for h in (reader.fieldnames or [])}
    if "name" not in headers or not ({"phone", "email"} & headers):
        raise Problem(422, "csv-invalid", "The CSV needs a name column and a phone or email column")
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for number, record in enumerate(reader, start=2):
        if len(rows) + len(errors) >= row_limit:
            raise Problem(402, "quota-exceeded", "Too many rows for this plan", limit=row_limit)
        if None in record:
            errors.append({"row": number, "reason": "extra-columns"})
            continue
        record = {(k or "").strip().lower(): (v or "").strip() for k, v in record.items()}
        if not record.get("name"):
            errors.append({"row": number, "reason": "missing-name"})
            continue
        phone = record.get("phone")
        if phone and not normalize_phone(phone):
            errors.append({"row": number, "reason": "invalid-phone"})
            continue
        if not phone and not record.get("email"):
            errors.append({"row": number, "reason": "missing-contact"})
            continue
        rows.append(
            {
                "name": record["name"],
                "phone": phone or None,
                "email": record.get("email") or None,
                "external_ref": record.get("external_ref") or None,
                "_row": number,
            }
        )
    return rows, errors


async def deliver_pending(
    session: AsyncSession, platform: Platform, settings: Settings, *, limit: int = 100
) -> int:
    """Send invitations that waited for quiet hours to end (or whose first send failed)."""
    at = now()
    eligible = (
        Invitation.status == "created",
        Invitation.channel != "link",
        Invitation.token_enc.is_not(None),
        Invitation.expires_at > at,
    )
    # A quiet tenant with a large backlog must not block the next tenant's invitations.
    queued = select(Invitation.tenant_id).where(*eligible).distinct().subquery()
    tenants = await session.execute(
        select(queued.c.tenant_id, OrgSettings.quiet_hours).outerjoin(
            OrgSettings, OrgSettings.tenant_id == queued.c.tenant_id
        )
    )
    allowed = {tenant: hours for tenant, hours in tenants if not defer_invitation(at, hours)}
    if not allowed:
        return 0
    rows = (
        await session.scalars(
            select(Invitation)
            .where(*eligible, Invitation.tenant_id.in_(allowed.keys()))
            .order_by(Invitation.updated_at, Invitation.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    sent = 0
    for inv in rows:
        if defer_invitation(now(), allowed[inv.tenant_id]):
            continue
        interview = await session.get(Interview, inv.interview_id)
        if not inv.token_enc or interview is None or inv.expires_at <= now():
            continue
        token = dec(inv.tenant_id, inv.token_enc)
        ok, error = await _send(
            platform,
            settings,
            inv,
            interview,
            token,
            inv.channel,
            dec(inv.tenant_id, inv.phone_enc) or None,
            dec(inv.tenant_id, inv.email_enc) or None,
            interview.company_name,
        )
        inv.delivery = [
            *inv.delivery,
            {
                "at": now().isoformat(),
                "channel": inv.channel,
                "ok": ok,
                **({"error": error} if error else {}),
            },
        ]
        if ok:
            inv.status = "sent"
            inv.last_sent_at = now()
            sent += 1
    return sent


async def remind(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    inv: Invitation,
    interview: Interview,
) -> bool:
    """Remind with the same link (max two, spec §3): the link is regenerated, the old one stays
    valid because only its hash is stored."""
    if (
        interview.status != "open"
        or inv.status not in {"sent", "opened", "interrupted"}
        or inv.channel == "link"
        or inv.reminders_sent >= 2
        or inv.last_sent_at is None
        or inv.expires_at <= now()
    ):
        return False
    org = await session.get(OrgSettings, inv.tenant_id)
    if defer_invitation(now(), org.quiet_hours if org else None):
        return False
    token = dec(inv.tenant_id, inv.token_enc)
    if not token:
        return False
    subject, body = messages.reminder(
        language=interview.language,
        title=interview.title,
        deadline=inv.expires_at,
        link=room_link(settings, token, interview.language),
    )
    to = dec(inv.tenant_id, inv.email_enc if inv.channel == "email" else inv.phone_enc)
    try:
        await platform.send_message(
            channel=inv.channel,
            to=to,
            text=body,
            subject=subject,
            org_id=inv.tenant_id,
            locale=interview.language,
            idempotency_key=f"sohbat:inv:{inv.id}:remind:{inv.reminders_sent + 1}",
            ref=f"sohbat:inv:{inv.id}",
        )
    except Problem:
        return False
    inv.reminders_sent += 1
    inv.last_sent_at = now()
    inv.delivery = [*inv.delivery, {"at": now().isoformat(), "reminder": inv.reminders_sent}]
    return True


async def revoke(session: AsyncSession, inv: Invitation) -> None:
    if inv.status in {"in_progress", "completed", "revoked", "expired", "withdrawn"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    inv.status = "revoked"
    invitation_changed(session, inv, "revoked")


async def extend(inv: Invitation, days: int) -> None:
    if inv.status in {"completed", "revoked", "withdrawn"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    base = max(inv.expires_at, now())
    inv.expires_at = base + timedelta(days=days)
    if inv.status == "expired":
        inv.status = "opened"


async def expire_due(session: AsyncSession) -> int:
    """Hourly: an invitation not started by its deadline expires (spec §4)."""
    rows = (
        await session.scalars(
            select(Invitation).where(
                Invitation.status.in_(("created", "sent", "opened", "interrupted")),
                Invitation.expires_at < now(),
            )
        )
    ).all()
    for inv in rows:
        inv.status = "expired"
        invitation_changed(session, inv, "expired")
    return len(rows)


async def close_interview(session: AsyncSession, interview: Interview) -> None:
    """Close the round: unstarted invitations expire, the public link stops, sessions in progress
    run to their end."""
    if interview.status == "closed":
        return
    interview.version += 1
    interview.status = "closed"
    interview.closed_at = now()
    interview.public_link_enabled = False
    link = await active_link(session, interview.id)
    if link is not None:
        link.status = "closed"
    rows = (
        await session.scalars(
            select(Invitation)
            .where(
                Invitation.interview_id == interview.id,
                Invitation.status.in_(("created", "sent", "opened", "paused_alt")),
            )
            .with_for_update()
        )
    ).all()
    for inv in rows:
        inv.status = "expired"
        invitation_changed(session, inv, "expired")


def contact_of(inv: Invitation) -> dict[str, str]:
    return {
        "name": dec(inv.tenant_id, inv.candidate_name_enc),
        "phone": dec(inv.tenant_id, inv.phone_enc),
        "email": dec(inv.tenant_id, inv.email_enc),
    }
