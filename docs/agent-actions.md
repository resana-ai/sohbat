# What the assistant can do in Sohbat

Printed by `python -m sohbat_api.mcp.actions`; do not edit it here. A test compares
it with the routes of the API: a new action without a tool or a reason fails.

- `read` looks. `write` changes only the person's own account or company and can be undone.
- `outward`: another person sees it, or it books or sends. It waits until the person agrees.
- `critical`: the tool does nothing. It answers with the page and what to fill in there.
- `(person)`: the route answers only a person. An agent gets the page, as for `critical`.

| Action of the API | Tool | Class | Page |
|---|---|---|---|
| `GET /me` | none: the page's own start-up call; core.whoami says who the person is | | |
| `GET /me/settings` | `get_my_settings` | read | `/me/settings` |
| `PATCH /me/settings` | `update_my_settings` | write | `/me/settings` |
| `GET /me/interviews` | `list_my_interviews` | read | `/me/interviews` |
| `GET /me/interviews/{session_id}` | `get_my_interview` | read | `/me/interviews` |
| `POST /me/interviews/{session_id}/deletion-requests` | `delete_my_interview` | critical | `/me/interviews` |
| `GET /me/export` | `export_my_data` | critical | `/me/settings` |
| `GET /practice/templates` | `list_practice_templates` | read | `/practice` |
| `GET /practice/templates/{template_id}` | `list_practice_templates` | read | |
| `POST /practice/job-imports` | `start_practice` | write | |
| `GET /practice/job-imports/{import_id}` | `start_practice` | write | |
| `POST /practice/sessions` | `start_practice` | write | |
| `GET /practice/sessions` | `list_practice_sessions` | read | `/practice` |
| `GET /practice/sessions/{session_id}` | `get_practice_session` | read | `/practice/sessions/{session_id}` |
| `GET /practice/sessions/{session_id}/feedback` | `get_practice_feedback` | read | `/practice/sessions/{session_id}` |
| `POST /practice/sessions/{session_id}/retry` | `retry_practice_question` | write | `/practice/sessions/{session_id}` |
| `POST /practice/sessions/{session_id}/feedback-rating` | `rate_practice_feedback` | write | `/practice/sessions/{session_id}` |
| `POST /practice/sessions/{session_id}/keep-audio` | `keep_practice_audio` | write | `/practice/sessions/{session_id}` |
| `DELETE /practice/sessions/{session_id}` | `delete_practice_session` | critical | `/practice/sessions/{session_id}` |
| `POST /practice/plans` | `create_practice_plan` | write | `/practice/plan` |
| `GET /practice/plans/{plan_id}` | `get_practice_plan` | read | `/practice/plan` |
| `GET /practice/plans` | `list_practice_plans` | read | `/practice/plan` |
| `PATCH /practice/plans/{plan_id}` | `update_practice_plan` | write | `/practice/plan` |
| `DELETE /practice/plans/{plan_id}` | `delete_practice_plan` | critical | `/practice/plan` |
| `GET /practice/progress` | `get_practice_progress` | read | `/practice/progress` |
| `GET /kit-templates` | `list_kit_templates` | read | `/org/kits` |
| `GET /kit-versions` | `search_kit_versions` | read | `/org/kits` |
| `GET /kits` | `list_kits` | read | `/org/kits` |
| `POST /kits` | `create_interview_kit` | write | |
| `GET /kits/{kit_id}` | `get_kit` | read | `/org/kits/{kit_id}` |
| `PATCH /kits/{kit_id}` | `update_kit` | write | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/draft-questions` | `draft_kit_questions` | write | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/lint` | `check_kit` | read | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/publish` | `publish_kit` | outward | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/reopen` | `reopen_kit` | write | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/preview-sessions` | `preview_kit` | write | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/duplicate` | `duplicate_kit` | write | `/org/kits/{kit_id}` |
| `POST /kits/{kit_id}/archive` | `archive_kit` | write | `/org/kits/{kit_id}` |
| `GET /kits/{kit_id}/versions` | `list_kit_versions` | read | `/org/kits/{kit_id}` |
| `GET /kit-versions/{version_id}` | `get_kit_version` | read | `/org/kits` |
| `GET /question-bank` | `list_question_bank` | read | `/org/question-bank` |
| `POST /question-bank` | `add_bank_question` | write | `/org/question-bank` |
| `PATCH /question-bank/{item_id}` | `update_bank_question` | write | `/org/question-bank` |
| `DELETE /question-bank/{item_id}` | `delete_bank_question` | critical | `/org/question-bank` |
| `GET /interviews` | `list_interviews` | read | |
| `POST /interviews` | `create_interview` | write | `/org/interviews` |
| `GET /interviews/{interview_id}` | `get_interview` | read | `/org/interviews/{interview_id}` |
| `PATCH /interviews/{interview_id}` | `update_interview` | outward | `/org/interviews/{interview_id}` |
| `POST /interviews/{interview_id}/close` | `close_interview` | outward | `/org/interviews/{interview_id}` |
| `POST /interviews/{interview_id}/invitations` | `invite_to_ai_interview` | outward | |
| `POST /interviews/{interview_id}/invitation-imports` | `invite_candidates_from_list` | outward | `/org/interviews/{interview_id}/invite` |
| `GET /interviews/{interview_id}/invitations` | `list_invitations` | read | `/org/interviews/{interview_id}` |
| `GET /invitations/{invitation_id}` | `get_invitation` | read | `/org/interviews` |
| `POST /invitations/{invitation_id}/remind` | `remind_candidate` | outward | `/org/interviews` |
| `POST /invitations/{invitation_id}/revoke` | `revoke_invitation` | outward | `/org/interviews` |
| `POST /invitations/{invitation_id}/extend` | `extend_invitation` | outward | `/org/interviews` |
| `POST /interviews/{interview_id}/public-link/rotate` | `renew_public_link` | outward | `/org/interviews/{interview_id}` |
| `GET /alternative-requests` | `list_alternative_requests` | read | `/org/requests` |
| `POST /alternative-requests/{request_id}/resolve` | `resolve_alternative_request` | outward | `/org/requests` |
| `GET /public/room-preparation` | none: only the candidate's browser can measure its connection to the room and microphone level | | |
| `GET /room/{token}` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/claim` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/network-check` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/consents` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/accommodations` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/alternative-request` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/join` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /room/{token}/withdraw` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /media/webhook` | none: webhook of the video server | | |
| `GET /sessions/{session_id}/state` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `GET /sessions/{session_id}/events` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /sessions/{session_id}/code-runs` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `GET /sessions/{session_id}/code-runs/{run_id}` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /sessions/{session_id}/heartbeat` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `PUT /sessions/{session_id}/draft` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /sessions/{session_id}/text-turns` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /sessions/{session_id}/async-answers` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `HEAD /uploads/{upload_id}` | none: raw file bytes from the browser | | |
| `PATCH /uploads/{upload_id}` | none: raw file bytes from the browser | | |
| `PUT /sessions/{session_id}/recording` | none: raw file bytes from the browser | | |
| `POST /sessions/{session_id}/end` | none: the interview room: the candidate answers, agrees and leaves themselves, never an assistant | | |
| `POST /sessions/{session_id}/human-review-requests` | `ask_for_human_review` | outward | `/me/interviews` |
| `GET /interviews/{interview_id}/sessions` | `list_interview_sessions` | read | |
| `GET /sessions/by-ref` | `list_interview_sessions` | read | |
| `GET /sessions/{session_id}/report` | `get_interview_report` | read | |
| `GET /sessions/{session_id}/transcript` | `get_interview_transcript` | read | `/org/sessions/{session_id}` |
| `GET /sessions/{session_id}/media-url` | none: a signed address: the recording plays on the report's page | | |
| `POST /sessions/{session_id}/reviews` | `review_interview` | critical | `/org/sessions/{session_id}` |
| `GET /sessions/{session_id}/reviews` | `list_interview_reviews` | read | `/org/sessions/{session_id}` |
| `POST /sessions/{session_id}/transcript-corrections` | `correct_transcript` | critical | `/org/sessions/{session_id}` |
| `GET /human-review-requests` | `list_review_requests` | read | `/org/requests` |
| `POST /interviews/{interview_id}/comparisons` | `compare_candidates` | read | `/org/compare` |
| `POST /interviews/{interview_id}/exports` | `export_interview_results` | critical | `/org/interviews/{interview_id}` |
| `POST /live-sessions` | `schedule_live_interview` | write | `/org/live` |
| `GET /live-sessions` | `list_live_interviews` | read | `/org/live` |
| `GET /live-sessions/{live_id}` | `get_live_interview` | read | `/org/live/{live_id}` |
| `PATCH /live-sessions/{live_id}` | `update_live_interview` | write | `/org/live/{live_id}` |
| `DELETE /live-sessions/{live_id}` | `cancel_live_interview` | outward | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/consent-links` | `send_consent_link` | outward | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/consent` | none: a person's own consent, by a private address and a one-time code | | |
| `POST /live-sessions/{live_id}/start` | `start_live_interview` | critical | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/stop` | `stop_live_interview` | critical | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/segments` | none: raw file bytes from the browser | | |
| `GET /live-sessions/{live_id}/coverage` | `get_live_coverage` | read | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/recording` | none: the recording of the call is added by the room | | |
| `GET /live-sessions/{live_id}/transcript` | `get_live_transcript` | read | `/org/live/{live_id}` |
| `GET /live-sessions/{live_id}/scorecard` | `get_scorecard` | read | `/org/live/{live_id}` |
| `POST /live-sessions/{live_id}/scorecard` | `submit_scorecard` | critical | `/org/live/{live_id}` |
| `GET /consents/{consent_token}` | none: a person's own consent, by a private address and a one-time code | | |
| `POST /consents/{consent_token}/otp` | none: a person's own consent, by a private address and a one-time code | | |
| `POST /consents/{consent_token}` | none: a person's own consent, by a private address and a one-time code | | |
| `GET /live-rooms/{live_id}` | none: a person's own consent, by a private address and a one-time code | | |
| `POST /live-rooms/{live_id}/consent` | none: a person's own consent, by a private address and a one-time code | | |
| `GET /org/settings` | `get_company_settings` | read | `/org/settings` |
| `PUT /org/settings` | `update_company_settings` | critical | `/org/settings` |
| `GET /org/usage` | `get_interview_usage` | read | `/org/usage` |
| `GET /org/fairness` | `get_fairness_report` | read | `/org/fairness` |
| `GET /ops/practice-templates` | none: Resana staff only: a person does it | | |
| `PATCH /ops/practice-templates/{template_id}` | none: Resana staff only: a person does it | | |
| `GET /ops/eval-runs` | none: Resana staff only: a person does it | | |
| `POST /ops/sessions/{session_id}/void` | none: Resana staff only: a person does it | | |
| `POST /integrations/vaght/rooms` | none: internal address of another product | | |
| `DELETE /integrations/vaght/rooms/{room_id}` | none: internal address of another product | | |
