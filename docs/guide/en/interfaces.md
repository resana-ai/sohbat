# Sohbat · Interfaces

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md) · [فارسی](../fa/interfaces.md)

Combine available rounds with Vaght event types and Tavan assessments through Core. Confirm the correct kit version before using a booking link.

<p align="center"><img src="../figures/connections.svg" alt="Service handoff and event delivery" width="496"></p>

Use the service base URL and audience-bound token for the target environment. Substitute identifiers from an authorized record. Inspect parameters, request fields and response types in the interactive reference before sending a request.

[Interactive reference](../../../apps/web/public/reference/index.html) · [Connections](../../explore.html?lang=en#connections) · [Filter tools](../../explore.html?lang=en#tools)

## Declared scopes

A dash means the public entry does not assert that flag. Verify effective permissions for the current session.

| Scope | Purpose | Assistant | Staff only |
| --- | --- | --- | --- |
| `sohbat.practice:write` | Practise interviews, plans and progress | Yes | — |
| `sohbat.kits:read` | See interview kits and the question bank | Yes | — |
| `sohbat.kits:write` | Create and edit interview kits | Yes | — |
| `sohbat.interviews:read` | See interview rounds | Yes | — |
| `sohbat.interviews:write` | Create interview rounds and invite candidates | Yes | — |
| `sohbat.reports:read` | See interview reports and transcripts | Yes | — |
| `sohbat.reviews:write` | Review reports, record decisions, correct transcripts | — | — |
| `sohbat.live:write` | Run live interviews with the assistant and submit scorecards | — | — |
| `sohbat.bookings:write` | Schedule and cancel Vaght interview rooms | — | — |
| `sohbat.org:admin` | Organisation settings, usage and fairness monitoring | — | — |
| `sohbat.ops` | Resana support operations (staff only) | — | Yes |

## MCP tools

<p align="center"><img src="../figures/tools.svg" alt="Workflow, tools and verification" width="496"></p>

Each row names a tool and its declared class. Read the tool policy and approval steps before a change.

| Tool | Class | Activation indicated in the reference |
| --- | --- | --- |
| `sohbat.correct_transcript` | `critical` | No |
| `sohbat.delete_bank_question` | `critical` | No |
| `sohbat.delete_my_interview` | `critical` | No |
| `sohbat.delete_practice_plan` | `critical` | No |
| `sohbat.delete_practice_session` | `critical` | No |
| `sohbat.export_interview_results` | `critical` | No |
| `sohbat.export_my_data` | `critical` | No |
| `sohbat.review_interview` | `critical` | No |
| `sohbat.start_live_interview` | `critical` | No |
| `sohbat.stop_live_interview` | `critical` | No |
| `sohbat.submit_scorecard` | `critical` | No |
| `sohbat.update_company_settings` | `critical` | No |
| `sohbat.ask_for_human_review` | `outward` | No |
| `sohbat.cancel_live_interview` | `outward` | No |
| `sohbat.close_interview` | `outward` | No |
| `sohbat.extend_invitation` | `outward` | No |
| `sohbat.invite_candidates_from_list` | `outward` | No |
| `sohbat.invite_to_ai_interview` | `outward` | No |
| `sohbat.publish_kit` | `outward` | No |
| `sohbat.remind_candidate` | `outward` | No |
| `sohbat.renew_public_link` | `outward` | No |
| `sohbat.resolve_alternative_request` | `outward` | No |
| `sohbat.revoke_invitation` | `outward` | No |
| `sohbat.send_consent_link` | `outward` | No |
| `sohbat.update_interview` | `outward` | No |
| `sohbat.check_kit` | `read` | No |
| `sohbat.compare_candidates` | `read` | No |
| `sohbat.get_company_settings` | `read` | No |
| `sohbat.get_fairness_report` | `read` | No |
| `sohbat.get_interview` | `read` | No |
| `sohbat.get_interview_report` | `read` | No |
| `sohbat.get_interview_transcript` | `read` | No |
| `sohbat.get_interview_usage` | `read` | No |
| `sohbat.get_invitation` | `read` | No |
| `sohbat.get_kit` | `read` | No |
| `sohbat.get_kit_version` | `read` | No |
| `sohbat.get_live_coverage` | `read` | No |
| `sohbat.get_live_interview` | `read` | No |
| `sohbat.get_live_transcript` | `read` | No |
| `sohbat.get_my_interview` | `read` | No |
| `sohbat.get_my_settings` | `read` | No |
| `sohbat.get_practice_feedback` | `read` | No |
| `sohbat.get_practice_plan` | `read` | No |
| `sohbat.get_practice_progress` | `read` | No |
| `sohbat.get_practice_session` | `read` | No |
| `sohbat.get_scorecard` | `read` | No |
| `sohbat.list_alternative_requests` | `read` | No |
| `sohbat.list_interview_reviews` | `read` | No |
| `sohbat.list_interview_sessions` | `read` | No |
| `sohbat.list_interviews` | `read` | No |
| `sohbat.list_invitations` | `read` | No |
| `sohbat.list_kit_templates` | `read` | No |
| `sohbat.list_kit_versions` | `read` | No |
| `sohbat.list_kits` | `read` | No |
| `sohbat.list_live_interviews` | `read` | No |
| `sohbat.list_my_interviews` | `read` | No |
| `sohbat.list_practice_plans` | `read` | No |
| `sohbat.list_practice_sessions` | `read` | No |
| `sohbat.list_practice_templates` | `read` | No |
| `sohbat.list_question_bank` | `read` | No |
| `sohbat.list_review_requests` | `read` | No |
| `sohbat.search_kit_versions` | `read` | No |
| `sohbat.search_records` | `read` | No |
| `sohbat.add_bank_question` | `write` | No |
| `sohbat.archive_kit` | `write` | No |
| `sohbat.create_interview` | `write` | No |
| `sohbat.create_interview_kit` | `write` | No |
| `sohbat.create_practice_plan` | `write` | No |
| `sohbat.draft_kit_questions` | `write` | No |
| `sohbat.duplicate_kit` | `write` | No |
| `sohbat.keep_practice_audio` | `write` | No |
| `sohbat.preview_kit` | `write` | No |
| `sohbat.rate_practice_feedback` | `write` | No |
| `sohbat.reopen_kit` | `write` | No |
| `sohbat.retry_practice_question` | `write` | No |
| `sohbat.schedule_live_interview` | `write` | No |
| `sohbat.start_practice` | `write` | No |
| `sohbat.update_bank_question` | `write` | No |
| `sohbat.update_kit` | `write` | No |
| `sohbat.update_live_interview` | `write` | No |
| `sohbat.update_my_settings` | `write` | No |
| `sohbat.update_practice_plan` | `write` | No |

## Events

| Direction | Published contract names |
| --- | --- |
| Publishes | `sohbat.practice.completed`, `sohbat.session.completed`, `sohbat.report.ready`, `sohbat.invitation.status_changed` |
| Consumes | `core.dsr.requested`, `core.consent.revoked`, `core.user.deleted`, `core.member.removed`, `core.org.closed`, `core.product.uninstalled`, `core.entitlement.changed`, `core.message.failed`, `vaght.booking.created`, `vaght.booking.rescheduled`, `vaght.booking.cancelled` |
| Webhooks | — |

Match the event identifier to the receiving record before replaying a delivery. Confirm the connection separately for this installation.

## HTTP operations

| Method | Path | Operation |
| --- | --- | --- |
| `GET` | `/v1/alternative-requests` | List Alt |
| `POST` | `/v1/alternative-requests/{request_id}/resolve` | Resolve |
| `GET` | `/v1/consents/{consent_token}` | Consent Page |
| `POST` | `/v1/consents/{consent_token}` | Submit Consent |
| `POST` | `/v1/consents/{consent_token}/otp` | Send Consent Code |
| `GET` | `/v1/human-review-requests` | List Human Review Requests |
| `POST` | `/v1/integrations/vaght/rooms` | Reserve |
| `DELETE` | `/v1/integrations/vaght/rooms/{room_id}` | Cancel |
| `GET` | `/v1/interviews` | List Interviews |
| `POST` | `/v1/interviews` | Create Interview |
| `GET` | `/v1/interviews/{interview_id}` | Get Interview |
| `PATCH` | `/v1/interviews/{interview_id}` | Patch Interview |
| `POST` | `/v1/interviews/{interview_id}/close` | Close |
| `POST` | `/v1/interviews/{interview_id}/comparisons` | Compare |
| `POST` | `/v1/interviews/{interview_id}/exports` | Export |
| `POST` | `/v1/interviews/{interview_id}/invitation-imports` | Import Invitations |
| `GET` | `/v1/interviews/{interview_id}/invitations` | List Invitations |
| `POST` | `/v1/interviews/{interview_id}/invitations` | Invite |
| `POST` | `/v1/interviews/{interview_id}/public-link/rotate` | Rotate |
| `GET` | `/v1/interviews/{interview_id}/sessions` | List Sessions |
| `GET` | `/v1/invitations/{invitation_id}` | Get Invitation |
| `POST` | `/v1/invitations/{invitation_id}/extend` | Extend |
| `POST` | `/v1/invitations/{invitation_id}/remind` | Remind |
| `POST` | `/v1/invitations/{invitation_id}/revoke` | Revoke |
| `GET` | `/v1/kit-templates` | Kit Templates |
| `GET` | `/v1/kit-versions` | Find Versions |
| `GET` | `/v1/kit-versions/{version_id}` | Get Version |
| `GET` | `/v1/kits` | List Kits |
| `POST` | `/v1/kits` | Create Kit |
| `GET` | `/v1/kits/{kit_id}` | Get Kit |
| `PATCH` | `/v1/kits/{kit_id}` | Patch Kit |
| `POST` | `/v1/kits/{kit_id}/archive` | Archive |
| `POST` | `/v1/kits/{kit_id}/draft-questions` | Draft Questions |
| `POST` | `/v1/kits/{kit_id}/duplicate` | Duplicate |
| `POST` | `/v1/kits/{kit_id}/lint` | Lint Kit |
| `POST` | `/v1/kits/{kit_id}/preview-sessions` | Preview |
| `POST` | `/v1/kits/{kit_id}/publish` | Publish Kit |
| `POST` | `/v1/kits/{kit_id}/reopen` | Reopen Kit |
| `GET` | `/v1/kits/{kit_id}/versions` | Versions |
| `GET` | `/v1/live-rooms/{live_id}` | Live Room |
| `POST` | `/v1/live-rooms/{live_id}/consent` | Live Room Consent |
| `GET` | `/v1/live-sessions` | List Live |
| `POST` | `/v1/live-sessions` | Create |
| `DELETE` | `/v1/live-sessions/{live_id}` | Cancel |
| `GET` | `/v1/live-sessions/{live_id}` | Get Live |
| `PATCH` | `/v1/live-sessions/{live_id}` | Patch Live |
| `POST` | `/v1/live-sessions/{live_id}/consent` | Interviewer Consent |
| `POST` | `/v1/live-sessions/{live_id}/consent-links` | Consent Links |
| `GET` | `/v1/live-sessions/{live_id}/coverage` | Coverage |
| `POST` | `/v1/live-sessions/{live_id}/recording` | Attach Recording |
| `GET` | `/v1/live-sessions/{live_id}/scorecard` | Get Scorecard |
| `POST` | `/v1/live-sessions/{live_id}/scorecard` | Post Scorecard |
| `POST` | `/v1/live-sessions/{live_id}/segments` | Add Segments |
| `POST` | `/v1/live-sessions/{live_id}/start` | Start |
| `POST` | `/v1/live-sessions/{live_id}/stop` | Stop |
| `GET` | `/v1/live-sessions/{live_id}/transcript` | Live Transcript |
| `GET` | `/v1/me` | Get Me |
| `GET` | `/v1/me/export` | Export Me |
| `GET` | `/v1/me/interviews` | My Interviews |
| `GET` | `/v1/me/interviews/{session_id}` | My Interview |
| `POST` | `/v1/me/interviews/{session_id}/deletion-requests` | Request Deletion |
| `GET` | `/v1/me/settings` | Get Settings Route |
| `PATCH` | `/v1/me/settings` | Patch Settings |
| `GET` | `/v1/ops/eval-runs` | Ops Eval Runs |
| `GET` | `/v1/ops/practice-templates` | Ops Templates |
| `PATCH` | `/v1/ops/practice-templates/{template_id}` | Ops Patch Template |
| `POST` | `/v1/ops/sessions/{session_id}/void` | Ops Void |
| `GET` | `/v1/org/fairness` | Fairness Monitor |
| `GET` | `/v1/org/settings` | Get Org Settings |
| `PUT` | `/v1/org/settings` | Put Org Settings |
| `GET` | `/v1/org/usage` | Usage |
| `POST` | `/v1/practice/job-imports` | Job Import |
| `GET` | `/v1/practice/job-imports/{import_id}` | Get Job Import |
| `GET` | `/v1/practice/plans` | List Plans |
| `POST` | `/v1/practice/plans` | Create Plan |
| `DELETE` | `/v1/practice/plans/{plan_id}` | Delete Plan |
| `GET` | `/v1/practice/plans/{plan_id}` | Get Plan |
| `PATCH` | `/v1/practice/plans/{plan_id}` | Patch Plan |
| `GET` | `/v1/practice/progress` | Progress |
| `GET` | `/v1/practice/sessions` | List Sessions |
| `POST` | `/v1/practice/sessions` | Start |
| `DELETE` | `/v1/practice/sessions/{session_id}` | Delete Session |
| `GET` | `/v1/practice/sessions/{session_id}` | Get Session |
| `GET` | `/v1/practice/sessions/{session_id}/feedback` | Get Feedback |
| `POST` | `/v1/practice/sessions/{session_id}/feedback-rating` | Rate |
| `POST` | `/v1/practice/sessions/{session_id}/keep-audio` | Keep Audio |
| `POST` | `/v1/practice/sessions/{session_id}/retry` | Retry |
| `GET` | `/v1/practice/templates` | List Templates |
| `GET` | `/v1/practice/templates/{template_id}` | Get Template |
| `GET` | `/v1/public/room-preparation` | Prepare For Interview |
| `GET` | `/v1/question-bank` | List Bank |
| `POST` | `/v1/question-bank` | Create Bank |
| `DELETE` | `/v1/question-bank/{item_id}` | Delete Bank |
| `PATCH` | `/v1/question-bank/{item_id}` | Patch Bank |
| `GET` | `/v1/room/{token}` | Get Room |
| `POST` | `/v1/room/{token}/accommodations` | Accommodations |
| `POST` | `/v1/room/{token}/alternative-request` | Alternative |
| `POST` | `/v1/room/{token}/claim` | Claim |
| `POST` | `/v1/room/{token}/consents` | Consents |
| `POST` | `/v1/room/{token}/join` | Join |
| `POST` | `/v1/room/{token}/network-check` | Network Check |
| `POST` | `/v1/room/{token}/withdraw` | Withdraw |
| `GET` | `/v1/sessions/by-ref` | By Ref |
| `POST` | `/v1/sessions/{session_id}/async-answers` | Async Answer |
| `POST` | `/v1/sessions/{session_id}/code-runs` | Run Code |
| `GET` | `/v1/sessions/{session_id}/code-runs/{run_id}` | Read Code Run |
| `PUT` | `/v1/sessions/{session_id}/draft` | Save Draft |
| `POST` | `/v1/sessions/{session_id}/end` | End |
| `GET` | `/v1/sessions/{session_id}/events` | Events |
| `POST` | `/v1/sessions/{session_id}/heartbeat` | Heartbeat |
| `POST` | `/v1/sessions/{session_id}/human-review-requests` | Human Review |
| `GET` | `/v1/sessions/{session_id}/media-url` | Media Url |
| `PUT` | `/v1/sessions/{session_id}/recording` | Upload Recording |
| `GET` | `/v1/sessions/{session_id}/report` | Get Report |
| `GET` | `/v1/sessions/{session_id}/reviews` | List Reviews |
| `POST` | `/v1/sessions/{session_id}/reviews` | Create Review |
| `GET` | `/v1/sessions/{session_id}/state` | State |
| `POST` | `/v1/sessions/{session_id}/text-turns` | Text Turn |
| `GET` | `/v1/sessions/{session_id}/transcript` | Get Transcript |
| `POST` | `/v1/sessions/{session_id}/transcript-corrections` | Correct |
| `HEAD` | `/v1/uploads/{upload_id}` | Head Upload |
| `PATCH` | `/v1/uploads/{upload_id}` | Patch Upload |

[Introduction](index.md) · [Features](features.md) · [AI agents](agents.md) · **Interfaces** · [Deployment](deployment.md)
