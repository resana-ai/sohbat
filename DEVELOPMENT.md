# Developing Sohbat

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## Who it is for and how it fits the Resana stack

| Person                                        | Uses                                                                                                  |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Job seeker                                    | `sohbat-web` (practice, plans, progress) and `sohbat-room` (the practice room)                        |
| Candidate of an employer                      | an invitation link → `sohbat-room` (no account needed), `/me/interviews` to see and delete their data |
| Recruiter, hiring manager, interviewer, admin | `sohbat-web` (`/org/*`), the MCP tools through Copilot, events into Kadr and Niroo                    |

Sohbat runs **on Resana Core v2**: people sign in with Resana (OIDC), organisations and roles come
from Core, messages, files, documents, consent grants, usage, notifications, audit, AI and
approvals are Core's Platform API, and Core's MCP gateway is how agents (Copilot) reach Sohbat's
tools. Nothing here calls a model provider directly. Products never call each other: they meet
through the gateway and thin events.

```mermaid
flowchart LR
  subgraph People
    C["Candidate / job seeker"]
    R["Recruiter · interviewer"]
    A["Copilot (agent)"]
  end
  subgraph Sohbat
    WEB["sohbat-web<br/>Next.js BFF"]
    ROOM["sohbat-room<br/>Next.js, text-first interviews"]
    API["sohbat-api<br/>FastAPI · REST · MCP"]
    COND["sohbat-conductor<br/>realtime interviewer"]
    EVAL["sohbat-evaluator<br/>reports · feedback · scorecards"]
    MEDIA["sohbat-media<br/>LiveKit (optional)"]
    PG[("Postgres · RLS")]
    VK[("Valkey<br/>session bus")]
    S3[("S3<br/>recordings")]
    K{{"Kafka · outbox"}}
  end
  subgraph Core["Resana Core v2"]
    OIDC["OIDC · JWKS"]
    PLAT["Platform API<br/>authz · messages · files · usage · audit · AI"]
    GW["MCP gateway<br/>policy · approvals"]
  end
  C --> ROOM --> API
  C --> WEB --> API
  R --> WEB
  A --> GW -->|"exchanged token"| API
  ROOM <-->|"audio (WebRTC, TURN/443)"| MEDIA
  COND <--> MEDIA
  COND <--> VK
  COND --> API
  API --> PG & VK & S3
  API --> K
  K --> EVAL --> PG
  API --> PLAT
  EVAL --> PLAT
  WEB --> OIDC
```

## What is in the repository

| Path                         | What                                                                                              |
| ---------------------------- | ------------------------------------------------------------------------------------------------- |
| `apps/api`                   | `sohbat_api`: REST `/v1`, MCP `/mcp/`, outbox relay, event consumer, scheduled jobs, migrations   |
| `apps/conductor`             | `sohbat_conductor`: the interview as a state machine, text and LiveKit transports, turn detection |
| `apps/evaluator`             | `sohbat_evaluator`: scoring with verified quotes, practice feedback, scorecard drafts             |
| `apps/web`, `apps/room`      | the two Next.js 16 apps on `@resana/ui` (Persian first, RTL, Jalali, light and dark)              |
| `packages/py-common`         | `sohbat_common`: Persian text, quotes, events, the session bus, the Core client, media            |
| `deploy/resana/product.yaml` | **the manifest**: clients, scopes, tool classes, events, plans; Core reads it                     |
| `deploy/helm/sohbat`         | Helm chart on `resana-service` (probes, HPA/KEDA, PDB, NetworkPolicy, CronJobs, ExternalSecret)   |
| `contracts/`                 | OpenAPI (`openapi/`) and CloudEvents schemas (`events/`, with the ones consumed)                  |
| `prompts/sohbat`             | versioned prompts and their evaluation sets                                                       |
| `docs/`                      | spec, ADRs, threat model, runbooks, configuration, integration requests, status                   |

## Interfaces

### REST (`/v1`)

121 operations in [`contracts/openapi/sohbat.json`](contracts/openapi/sohbat.json): RFC 9457 problems
(`https://sohbat.resana.ai/problems/<slug>`), cursor pagination (`limit` ≤ 100), `Idempotency-Key` on
POSTs, `ETag`/`If-Match`, `RateLimit-*` headers. Groups: practice, kits and the question bank,
interviews and invitations, the candidate's room (`/room/{token}`, session token after joining), reports
and reviews, live sessions, `/me`, organisation settings/usage/fairness, operations.

### MCP (`/mcp/`, through Core's gateway as `sohbat.<tool>`)

| Tool                                         | Class       | Scope                                           | What                                                                                                             |
| -------------------------------------------- | ----------- | ----------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `start_practice`                             | write       | `sohbat.practice:write`                         | a practice session for the person; they do it themselves                                                         |
| `create_interview_kit`                       | write       | `sohbat.kits:write`                             | a draft kit from a role or a job text, with the fairness lint; never published                                   |
| `list_interviews`, `list_interview_sessions` | read        | `sohbat.interviews:read`, `sohbat.reports:read` | rounds and their sessions with `external_ref`                                                                    |
| `get_interview_report`                       | read        | `sohbat.reports:read`                           | scores with quote counts and the human review; `needs_human_review: true`; never a decision, transcript or audio |
| `invite_to_ai_interview`                     | **outward** | `sohbat.interviews:write`                       | invites a candidate; Core's policy holds it for a person's approval first (`pending_approval`)                   |

Core calls the tools with an RFC 8693 exchanged token (`aud: sohbat`, the person as `sub`, `act` =
Core's run and agent): Sohbat accepts it like the person's own token and records `act`. See
[ADR 0007](docs/adr/0007-runs-on-resana-core-v2.md).

### Events (CloudEvents, thin: ids and statuses only)

Published (schemas in [`contracts/events`](contracts/events)): `sohbat.practice.completed`,
`sohbat.session.completed`, `sohbat.report.ready`, `sohbat.invitation.status_changed`. Every one
carries the caller's `external_ref` where there is one, and never a name, contact, score or quote.
Consumed: `core.dsr.requested`, `core.consent.revoked`, `core.user.deleted`, `core.member.removed`,
`core.org.closed`, `core.product.uninstalled`, `core.entitlement.changed`, `core.message.failed`, and
Vaght's `vaght.booking.*` (behind a setting). Handlers are idempotent on the event id.

## Run it

Use Python 3.14 with `uv`, Node.js 22.12 or later, pnpm 10.28.0 and Docker Compose. The default environment connects to an existing Core instance. Register the panel and room redirects before starting. See [installation and the first text interview](docs/getting-started.md).

```sh
make install
make dev
```

The [development services](compose.yaml) expose the panel on port 3800, room on 3810 and API on 8800. Set `CORE_URL` to the browser-facing issuer and `CORE_INTERNAL_URL` to the same Core instance as seen from the containers. `SOHBAT_PLATFORM_MODE=fake` substitutes the API’s platform adapter. The panel still needs an OpenID Connect issuer.

For an existing stack, use [external Core](docs/external-core.md). Voice requires the optional media transport, transcription and separate consent. Text practice remains available without media access.

### Configuration

Environment only (`SOHBAT_*`), documented in [`docs/configuration.md`](docs/configuration.md)
(generated from the settings classes; CI fails when it is stale).

## Tests

```bash
make test-unit          # no Docker
make test-integration   # PostgreSQL 18, Valkey and MinIO through Testcontainers
make test-web           # Vitest of both web apps
make check-contracts    # the manifest and event schemas against a Resana Core checkout
make e2e                # Playwright (fa, mobile, en) with axe, against the compose stack
```

Unit tests cover the rules (fairness linter on 50 violating questions ≥ 95%, quote verification,
the interview engine, turn detection, recording consent); integration tests run the real app against
a real database with row-level security (a practice session, a whole interview round with the real
conductor engine, reviews, corrections, the assistant, jobs, events, MCP with Core-shaped tokens);
contract tests hold the OpenAPI document and the event schemas.

## Security and privacy in short

- Row-level security on `tenant_id` for every table; the app role is not a superuser. A person's
  practice lives in their own tenant, so one person can never read another's.
- Text of transcripts is encrypted per tenant; contact details are stored encrypted and searched by
  keyed hash only.
- The evaluator's input schema is text only and refuses any other field; tests enforce it.
- Recording needs the candidate's own consent; without it no recorder starts and no object exists.
- Playback is a five-minute signed link, never a download, every play audited through Core.
- See [`docs/threat-model.md`](docs/threat-model.md) and the [runbooks](docs/runbooks).

Licence: proprietary (Resana AI). © Resana AI.

### Search from Core

Workspace search is **off by default** pending an owner decision. The disabled
tool is omitted from the shipped manifest and MCP listing. After explicit approval,
the operator can add `search_records: read` under `tools` in a separate Sohbat
manifest and point `SOHBAT_MANIFEST_PATH` and Core's registry at that same
manifest. The read-only MCP tool requires the recruiter role and
`sohbat.interviews:read`. It searches interview titles in the active organization.
Callers that also have `sohbat.kits:read` can find kits by title and role. Set
`SOHBAT_WEB_URL` to the same public origin for Core and Sohbat so Core can
validate the links. The input contains `q` (up to 100 characters) and an optional
`limit` (1–50, default 10). The result contains a combined total and matching
IDs, titles, status notes, kinds and links. It excludes candidate records,
transcripts, invitations, questions, recordings and reports.

### Selecting interview scorecards

In **Interview rounds** or **Live interviews**, search using part of the role or title. You
can type role names in English or Persian. Enter the exact published version number using Latin,
Persian or Arabic digits. The results include the full match count and page navigation. Each
selection shows the title, duration and publishing date. Changing the search clears the selection.

Choose **Retired** to inspect older versions. Interviews scheduled with them retain their original
questions and rubrics. For new interviews, return to **Published** and choose a scorecard. If it
changed during setup, refresh the results and choose the new version before trying again.

- `GET /v1/kit-versions` is tenant-scoped. Query by `q`, exact template `role`, positive integer
  `version` or `status=published|retired`. Continue with `cursor` from `next_cursor`. Responses
  contain labels and snapshot identifiers. Questions and scoring rubrics stay out of search.
- When creating an interview through `POST /v1/interviews` or `POST /v1/live-sessions`, send
  the parent `kit_id` and the selected snapshot's `id` as `kit_version_id`. A mismatch returns 409. Existing API clients can still submit only `kit_id` for the current published version.
- An explicit scorecard replacement for a scheduled live session must refer to a current published
  snapshot. Changing the schedule alone preserves the existing version.
