# Integration requests

What Sohbat needs from the shared Core and from other products, and how Sohbat's side was tested.
Each request names the repository, the file or endpoint, what it must do and how to check it.

## Resana Core v2 (`resana-core`)

1. **Speech synthesis and streaming transcription in the AI layer.**
   `POST /platform/v1/ai/audio/transcriptions` exists (batch, multipart) and Sohbat uses it for
   uploaded and room audio. There is no synthesis (`/ai/audio/speech`) and no streaming
   transcription. Without them the interviewer's voice is the _browser's_ own synthesis, marked as
   such, and the first-turn latency of a voice interview is bounded by a batch call (spec §12 asks for
   p95 ≤ 1.2 s with prebuilt audio). Needed: a synthesis endpoint (text, language, speed → audio) and
   a streaming transcription socket. Test: set `SOHBAT_SPEECH_ENABLED=true` and
   `SOHBAT_CONDUCTOR_SPEECH_ENABLED=true`; Sohbat's `CoreSpeech` already calls the first.
2. **A description of an outward action for the approval card.** The spec's approval card for
   `invite_to_ai_interview` shows organisation and role, the candidate's name and channel, the deadline,
   the message and that the interview is run by an AI. Core's gateway builds the approval from the
   tool's arguments only. Needed: let a product return (or register per tool) a short localized summary
   (`{en, fa}`) for a pending call, or a `describe` MCP annotation. Test: call
   `sohbat.invite_to_ai_interview` through `/mcp` and read `GET /platform/v1/approvals/{id}`.
3. **KEDA on a Valkey stream** in the `resana-service` chart. The conductor should scale on the queue of
   sessions waiting for an interviewer (`sohbat:waiting`); the chart offers Kafka lag, CPU and cron only,
   so the conductor scales on CPU plus a daytime cron until a `redis-streams` trigger exists.
4. **Consent grants for people without an account.** `POST /grants` needs a `contact` for a non-account
   subject; Sohbat keeps a candidate's consents (AI processing, recording, model improvement) itself
   and creates a Core grant only for a person who has an account, so that person can revoke the
   recording in Core. Needed: a grant for a product reference without a contact, or a Core consent
   page that takes a product's own link. Test: `core.consent.revoked` for a grant id removes the
   recording (covered by `test_events_and_jobs.py`).
5. **Audit trail read for the candidate.** Sohbat writes every report view, playback, decision and
   retention change to `POST /platform/v1/audit/events`; a candidate's right to see who looked at their
   interview needs a filtered read of that trail by subject.

## Kadr, Niroo (applicant tracking)

- Consume `sohbat.invitation.status_changed`, `sohbat.session.completed` and `sohbat.report.ready`
  (schemas in `contracts/events`); correlate by `external_ref`. Details come from
  `sohbat.get_interview_report` on the gateway, never from the event.
- Offer the step "AI interview" with `sohbat.invite_to_ai_interview` (outward: the recruiter's click is
  the approval; repeat the identical call after approving) and `sohbat.list_interview_sessions`.

## Vaght (scheduling)

Install both manifests in Core. Set `VAGHT_SOHBAT_ENABLED=true`,
`VAGHT_SOHBAT_URL=http://sohbat-api:8000` and `SOHBAT_VAGHT_ENABLED=true`.
For organisations with multiple published kits, map event types explicitly using
`SOHBAT_VAGHT_KITS={"et_example":"kit_example"}`. With no mapping, one published
kit is required. The selected host must be an interviewer or above in that organisation.

Vaght requests a Core service token for audience `sohbat` and scope
`sohbat.bookings:write`. Only `vaght-api` can reserve a room at
`POST /v1/integrations/vaght/rooms` or cancel it at
`DELETE /v1/integrations/vaght/rooms/{room_id}`. A reservation includes
`booking_id`, optional `previous_booking_id`, `event_type_id`, `interviewer_id`,
`title` and a timezone-aware `scheduled_at`. The response contains only
`id` and `room_url`. Keep both products on the same event bus so created,
rescheduled and cancelled events reach Sohbat even if the direct call times out.

## Tavan (assessments)

- The technical interview may open Tavan's room (`SOHBAT_TAVAN_ENABLED`, `SOHBAT_TAVAN_URL`); off until
  Tavan's player link format is fixed.

## Infrastructure

- **sohbat-media (LiveKit)**: server, TURN on UDP and TLS/443, Egress to the product's bucket. Not part
  of this repository; the chart's values name its address (`SOHBAT_LIVEKIT_URL`, `_PUBLIC_URL`, key and
  secret from the secret store). Without it every interview runs in text mode.

## How Sohbat's side was tested

Against Core v2's real shapes with stubs: `tests/unit/test_platform_http.py` (every Platform API call),
`test_core_scopes.py` (the manifest's core scopes against Core's own route table),
`tests/integration/test_mcp.py` (Core-shaped exchanged tokens), `make check-contracts` (manifest and event
schemas with Core's checkers); and live on the shared stack (see `docs/status.md`).
