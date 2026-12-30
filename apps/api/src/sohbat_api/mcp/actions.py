"""What a person does in Sohbat's pages, for the assistant: one line, one tool (``registry.py``).

``COVERED`` and ``NO_TOOL`` name the other routes; ``tests/unit/test_agent_actions.py`` compares the
three lists with the API, and docs/agent-actions.md is printed from here by
``python -m sohbat_api.mcp.actions``.
"""

from sohbat_api.mcp import Authority
from sohbat_api.mcp.registry import Action, table

READ, WRITE, OUTWARD, CRITICAL = Authority
# no tool returns a candidate's contact or an address that is a key
HIDDEN = frozenset({"phone", "email", "preferred_contact", "token", "session_token"})

PRACTICE = "sohbat.practice:write"
KITS_R, KITS_W = "sohbat.kits:read", "sohbat.kits:write"
ROUNDS_R, ROUNDS_W = "sohbat.interviews:read", "sohbat.interviews:write"
REPORTS, REVIEWS, LIVE, ORG = (
    "sohbat.reports:read",
    "sohbat.reviews:write",
    "sohbat.live:write",
    "sohbat.org:admin",
)

MINE, PLAN = "/practice/sessions/{session_id}", "/practice/plan"
KIT, BANK = "/org/kits/{kit_id}", "/org/question-bank"
ROUND, SESSION, LIVE_PAGE = (
    "/org/interviews/{interview_id}",
    "/org/sessions/{session_id}",
    "/org/live/{live_id}",
)

ACTIONS = (
    # practice, for the person themselves
    Action("list_practice_templates", READ, PRACTICE, "GET /practice/templates", "/practice", "List ready practice interviews by role, language, type and length.", row="/practice/{id}"),
    Action("list_practice_sessions", READ, PRACTICE, "GET /practice/sessions", "/practice", "List the person's practice interviews and their state.", row="/practice/sessions/{id}"),
    Action("get_practice_session", READ, PRACTICE, "GET /practice/sessions/{session_id}", MINE, "Read one practice interview of the person."),
    Action("get_practice_feedback", READ, PRACTICE, "GET /practice/sessions/{session_id}/feedback", MINE, "Read the feedback on a practice interview: strengths, gaps and next steps."),
    Action("retry_practice_question", WRITE, PRACTICE, "POST /practice/sessions/{session_id}/retry", MINE, "Prepare one practice question again, so that the person can answer it better.", undo="delete it on the page"),
    Action("rate_practice_feedback", WRITE, PRACTICE, "POST /practice/sessions/{session_id}/feedback-rating", MINE, "Say whether the feedback on a practice was useful.", undo="rate_practice_feedback again"),
    Action("keep_practice_audio", WRITE, PRACTICE, "POST /practice/sessions/{session_id}/keep-audio", MINE, "Keep the recording of a practice longer.", undo="delete the practice on its page"),
    Action("delete_practice_session", CRITICAL, PRACTICE, "DELETE /practice/sessions/{session_id}", MINE, "Delete a practice interview with its recording for good."),
    Action("list_practice_plans", READ, PRACTICE, "GET /practice/plans", PLAN, "List the person's practice plans for an interview date."),
    Action("get_practice_plan", READ, PRACTICE, "GET /practice/plans/{plan_id}", PLAN, "Read one practice plan day by day."),
    Action("create_practice_plan", WRITE, PRACTICE, "POST /practice/plans", PLAN, "Make a practice plan up to an interview date, with reminders.", undo="pause it with update_practice_plan"),
    Action("update_practice_plan", WRITE, PRACTICE, "PATCH /practice/plans/{plan_id}", PLAN, "Change a practice plan: date, minutes a day, days off, reminder time, or pause it.", undo="update_practice_plan with the values in 'before'"),
    Action("delete_practice_plan", CRITICAL, PRACTICE, "DELETE /practice/plans/{plan_id}", PLAN, "Delete a practice plan for good."),
    Action("get_practice_progress", READ, PRACTICE, "GET /practice/progress", "/practice/progress", "Show how the person's interview skills changed over their practices."),
    Action("list_my_interviews", READ, PRACTICE, "GET /me/interviews", "/me/interviews", "List the AI interviews the person took as a candidate and what became of them."),
    Action("get_my_interview", READ, PRACTICE, "GET /me/interviews/{session_id}", "/me/interviews", "Read what a company measured in the person's own interview."),
    Action("ask_for_human_review", OUTWARD, PRACTICE, "POST /sessions/{session_id}/human-review-requests", "/me/interviews", "Ask that a person at the company looks at the candidate's interview again."),
    Action("delete_my_interview", CRITICAL, PRACTICE, "POST /me/interviews/{session_id}/deletion-requests", "/me/interviews", "Ask for the person's interview data at a company to be deleted for good."),
    Action("get_my_settings", READ, PRACTICE, "GET /me/settings", "/me/settings", "Read the person's own practice settings."),
    Action("update_my_settings", WRITE, PRACTICE, "PATCH /me/settings", "/me/settings", "Change the person's language, reminder channel or how long practice audio is kept.", undo="update_my_settings with the earlier values", without=("model_improvement_opt_in",)),
    Action("export_my_data", CRITICAL, PRACTICE, "GET /me/export", "/me/settings", "Download everything Sohbat keeps about the person. The file is taken on the page."),
    # interview kits
    Action("list_kits", READ, KITS_R, "GET /kits", "/org/kits", "List the company's interview kits (question sets).", row="/org/kits/{id}"),
    Action("get_kit", READ, KITS_R, "GET /kits/{kit_id}", KIT, "Read an interview kit with its questions and scoring guide."),
    Action("list_kit_templates", READ, KITS_R, "GET /kit-templates", "/org/kits", "List ready templates for a new interview kit."),
    Action("list_kit_versions", READ, KITS_R, "GET /kits/{kit_id}/versions", KIT, "List the published versions of an interview kit."),
    Action("search_kit_versions", READ, KITS_R, "GET /kit-versions", "/org/kits", "Find published scorecards by title, role or exact version. Retired versions are for historical review only.", row="/org/kits/{kit_id}"),
    Action("get_kit_version", READ, KITS_R, "GET /kit-versions/{version_id}", "/org/kits", "Read one published version of an interview kit."),
    Action("update_kit", WRITE, KITS_W, "PATCH /kits/{kit_id}", KIT, "Edit the title or questions of a draft interview kit. A new doc replaces the whole one, so read get_kit first.", undo="update_kit with the values in 'before'"),
    Action("draft_kit_questions", WRITE, KITS_W, "POST /kits/{kit_id}/draft-questions", KIT, "Draft interview questions with AI from the text of a job ad.", undo="update_kit"),
    Action("check_kit", READ, KITS_R, "POST /kits/{kit_id}/lint", KIT, "Check an interview kit for unfair, leading or illegal questions."),
    Action("publish_kit", OUTWARD, KITS_W, "POST /kits/{kit_id}/publish", KIT, "Publish an interview kit as a fixed version that interviews can use. Review get_kit and pass its version as expected_version.", undo="reopen_kit"),
    Action("reopen_kit", WRITE, KITS_W, "POST /kits/{kit_id}/reopen", KIT, "Open a published interview kit for editing again. Running interviews keep their version.", undo="publish_kit"),
    Action("preview_kit", WRITE, KITS_W, "POST /kits/{kit_id}/preview-sessions", KIT, "Prepare a trial of an interview kit that the recruiter takes themselves; it is not counted.", undo="it ends by itself after three days"),
    Action("duplicate_kit", WRITE, KITS_W, "POST /kits/{kit_id}/duplicate", KIT, "Copy an interview kit.", undo="archive_kit"),
    Action("archive_kit", WRITE, KITS_W, "POST /kits/{kit_id}/archive", KIT, "Archive an interview kit that is no longer used.", undo="duplicate_kit"),
    Action("list_question_bank", READ, KITS_R, "GET /question-bank", BANK, "List the questions in the company's question bank."),
    Action("add_bank_question", WRITE, KITS_W, "POST /question-bank", BANK, "Add a question to the company's question bank.", undo="remove it on the page"),
    Action("update_bank_question", WRITE, KITS_W, "PATCH /question-bank/{item_id}", BANK, "Edit a question in the question bank.", undo="update_bank_question with the earlier text"),
    Action("delete_bank_question", CRITICAL, KITS_W, "DELETE /question-bank/{item_id}", BANK, "Delete a question from the question bank for good."),
    # interview rounds and invitations
    Action("get_interview", READ, ROUNDS_R, "GET /interviews/{interview_id}", ROUND, "Read one interview round: kit, deadline, texts and counts."),
    Action("create_interview", WRITE, ROUNDS_W, "POST /interviews", "/org/interviews", "Create an AI interview round from a published kit. It invites nobody.", undo="close_interview", without=("public_link", "max_public_sessions")),
    Action("update_interview", OUTWARD, ROUNDS_W, "PATCH /interviews/{interview_id}", ROUND, "Edit an interview round: title, deadline, texts for candidates, or switch its public link on or off.", undo="update_interview with the values in 'before'"),
    Action("close_interview", OUTWARD, ROUNDS_W, "POST /interviews/{interview_id}/close", ROUND, "Close an interview round. Invited candidates can no longer start."),
    Action("invite_candidates_from_list", OUTWARD, ROUNDS_W, "POST /interviews/{interview_id}/invitation-imports", ROUND + "/invite", "Invite many candidates to an interview round from a CSV list. deadline_days null uses the days of the round.", undo="revoke_invitation for each", must=("deadline_days",)),
    Action("list_invitations", READ, ROUNDS_R, "GET /interviews/{interview_id}/invitations", ROUND, "List the candidates invited to an interview round and how far they are."),
    Action("get_invitation", READ, ROUNDS_R, "GET /invitations/{invitation_id}", "/org/interviews", "Read one interview invitation: state, deadline and messages."),
    Action("remind_candidate", OUTWARD, ROUNDS_W, "POST /invitations/{invitation_id}/remind", "/org/interviews", "Send a reminder to a candidate who has not taken the interview."),
    Action("extend_invitation", OUTWARD, ROUNDS_W, "POST /invitations/{invitation_id}/extend", "/org/interviews", "Give a candidate more days for the interview."),
    Action("revoke_invitation", OUTWARD, ROUNDS_W, "POST /invitations/{invitation_id}/revoke", "/org/interviews", "Withdraw an interview invitation. Its link stops working."),
    Action("renew_public_link", OUTWARD, ROUNDS_W, "POST /interviews/{interview_id}/public-link/rotate", ROUND, "Make a new public link for an interview round. The old one stops working."),
    Action("list_alternative_requests", READ, ROUNDS_R, "GET /alternative-requests", "/org/requests", "List candidates who asked for another way than an AI interview."),
    Action("resolve_alternative_request", OUTWARD, ROUNDS_W, "POST /alternative-requests/{request_id}/resolve", "/org/requests", "Answer a candidate who asked for another way than an AI interview."),
    # results
    Action("get_interview_transcript", READ, REPORTS, "GET /sessions/{session_id}/transcript", SESSION, "Read the transcript of a candidate's interview."),
    Action("list_interview_reviews", READ, REPORTS, "GET /sessions/{session_id}/reviews", SESSION, "See what people decided about an interview and why."),
    Action("review_interview", CRITICAL, REVIEWS, "POST /sessions/{session_id}/reviews", SESSION, "Record the decision about a candidate after an interview. A person decides, on the report's page."),
    Action("correct_transcript", CRITICAL, REVIEWS, "POST /sessions/{session_id}/transcript-corrections", SESSION, "Correct a sentence in an interview transcript. It is evidence, so a person does it."),
    Action("list_review_requests", READ, REPORTS, "GET /human-review-requests", "/org/requests", "List candidates who asked that a person reviews their interview again."),
    Action("compare_candidates", READ, REPORTS, "POST /interviews/{interview_id}/comparisons", "/org/compare", "Compare the interviews of several candidates question by question."),
    Action("export_interview_results", CRITICAL, REPORTS, "POST /interviews/{interview_id}/exports", ROUND, "Export the results of an interview round to a file. The person downloads it on the page."),
    # the human interviewer's assistant
    Action("list_live_interviews", READ, LIVE, "GET /live-sessions", "/org/live", "List live interviews with a human interviewer.", row="/org/live/{id}"),
    Action("get_live_interview", READ, LIVE, "GET /live-sessions/{live_id}", LIVE_PAGE, "Read one live interview: time, kit, consent and state."),
    Action("schedule_live_interview", WRITE, LIVE, "POST /live-sessions", "/org/live", "Plan a live interview with a human interviewer and a kit. Nobody is told yet.", undo="cancel_live_interview"),
    Action("update_live_interview", WRITE, LIVE, "PATCH /live-sessions/{live_id}", LIVE_PAGE, "Change a live interview: title, time, kit or the topics already covered.", undo="update_live_interview with the values in 'before'"),
    Action("cancel_live_interview", OUTWARD, LIVE, "DELETE /live-sessions/{live_id}", LIVE_PAGE, "Cancel a live interview."),
    Action("send_consent_link", OUTWARD, LIVE, "POST /live-sessions/{live_id}/consent-links", LIVE_PAGE, "Send the candidate the page where they agree to notes being taken in a live interview."),
    Action("start_live_interview", CRITICAL, LIVE, "POST /live-sessions/{live_id}/start", LIVE_PAGE, "Start taking notes in a live interview. The interviewer presses the button in the room."),
    Action("stop_live_interview", CRITICAL, LIVE, "POST /live-sessions/{live_id}/stop", LIVE_PAGE, "Stop taking notes in a live interview."),
    Action("get_live_coverage", READ, LIVE, "GET /live-sessions/{live_id}/coverage", LIVE_PAGE, "See which topics a live interview has covered and which are open."),
    Action("get_live_transcript", READ, LIVE, "GET /live-sessions/{live_id}/transcript", LIVE_PAGE, "Read the notes of a live interview."),
    Action("get_scorecard", READ, LIVE, "GET /live-sessions/{live_id}/scorecard", LIVE_PAGE, "Read the interviewer's scorecard of a live interview."),
    Action("submit_scorecard", CRITICAL, LIVE, "POST /live-sessions/{live_id}/scorecard", LIVE_PAGE, "Fill in the scorecard of a live interview. The interviewer scores and submits it."),
    # the company
    Action("get_company_settings", READ, ORG, "GET /org/settings", "/org/settings", "Read the company's interview settings: modes, texts, how long recordings are kept."),
    Action("update_company_settings", CRITICAL, ORG, "PUT /org/settings", "/org/settings", "Change the company's interview settings, limits or retention."),
    Action("get_interview_usage", READ, ORG, "GET /org/usage", "/org/usage", "See how many interviews the company used and what they cost."),
    Action("get_fairness_report", READ, ORG, "GET /org/fairness", "/org/fairness", "See whether an interview round treats groups of candidates alike."),
)  # fmt: skip

# routes behind the six tools of tools.py
COVERED = {
    "GET /practice/templates/{template_id}": "list_practice_templates",
    "POST /practice/job-imports": "start_practice",
    "GET /practice/job-imports/{import_id}": "start_practice",
    "POST /practice/sessions": "start_practice",
    "POST /kits": "create_interview_kit",
    "GET /interviews": "list_interviews",
    "POST /interviews/{interview_id}/invitations": "invite_to_ai_interview",
    "GET /interviews/{interview_id}/sessions": "list_interview_sessions",
    "GET /sessions/by-ref": "list_interview_sessions",
    "GET /sessions/{session_id}/report": "get_interview_report",
}
_ROOM = (
    "the interview room: the candidate answers, agrees and leaves themselves, never an assistant"
)
_CONSENT = "a person's own consent, by a private address and a one-time code"
_STAFF = "Resana staff only: a person does it"
_BYTES = "raw file bytes from the browser"
NO_TOOL = {
    "GET /me": "the page's own start-up call; core.whoami says who the person is",
    "GET /public/room-preparation": (
        "only the candidate's browser can measure its connection to the room and microphone level"
    ),
    "GET /room/{token}": _ROOM,
    "POST /room/{token}/claim": _ROOM,
    "POST /room/{token}/network-check": _ROOM,
    "POST /room/{token}/consents": _ROOM,
    "POST /room/{token}/accommodations": _ROOM,
    "POST /room/{token}/alternative-request": _ROOM,
    "POST /room/{token}/join": _ROOM,
    "POST /room/{token}/withdraw": _ROOM,
    "GET /sessions/{session_id}/state": _ROOM,
    "GET /sessions/{session_id}/events": _ROOM,
    "POST /sessions/{session_id}/code-runs": _ROOM,
    "GET /sessions/{session_id}/code-runs/{run_id}": _ROOM,
    "POST /sessions/{session_id}/heartbeat": _ROOM,
    "PUT /sessions/{session_id}/draft": _ROOM,
    "POST /sessions/{session_id}/text-turns": _ROOM,
    "POST /sessions/{session_id}/async-answers": _ROOM,
    "POST /sessions/{session_id}/end": _ROOM,
    "HEAD /uploads/{upload_id}": _BYTES,
    "PATCH /uploads/{upload_id}": _BYTES,
    "PUT /sessions/{session_id}/recording": _BYTES,
    "POST /live-sessions/{live_id}/segments": _BYTES,
    "POST /live-sessions/{live_id}/recording": "the recording of the call is added by the room",
    "GET /sessions/{session_id}/media-url": "a signed address: the recording plays on the report's page",
    "POST /live-sessions/{live_id}/consent": _CONSENT,
    "GET /consents/{consent_token}": _CONSENT,
    "POST /consents/{consent_token}/otp": _CONSENT,
    "POST /consents/{consent_token}": _CONSENT,
    "GET /live-rooms/{live_id}": _CONSENT,
    "POST /live-rooms/{live_id}/consent": _CONSENT,
    "POST /media/webhook": "webhook of the video server",
    "GET /ops/practice-templates": _STAFF,
    "PATCH /ops/practice-templates/{template_id}": _STAFF,
    "GET /ops/eval-runs": _STAFF,
    "POST /ops/sessions/{session_id}/void": _STAFF,
    "POST /integrations/vaght/rooms": "internal address of another product",
    "DELETE /integrations/vaght/rooms/{room_id}": "internal address of another product",
}
# Scopes that no agent has yet: these tools answer "Missing scope" until the user allows the rows in
# reports/access-changes.md; then set ``agent: true`` in product.yaml and take the scope out here.
WAITING = frozenset({REVIEWS, LIVE, ORG})

# Their routes answer only a person. An agent gets the page and what to fill in there, until the
# user allows it (a row in reports/access-changes.md); then the name leaves this list.
PERSON: frozenset[str] = frozenset()


def document() -> str:
    from sohbat_api.mcp.tools import CATALOG

    classes = {name: authority.value for name, (authority, _) in CATALOG.items()}
    return table("Sohbat", ACTIONS, COVERED, NO_TOOL, classes, PERSON)


if __name__ == "__main__":
    import sys

    sys.stdout.write(document())
