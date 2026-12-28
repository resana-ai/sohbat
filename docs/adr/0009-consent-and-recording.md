# 0009 — Consent is separated; recording needs everyone

Status: accepted. Spec §10.1–2.

Decision: the AI disclosure (spoken and written, confirmed before the first question), processing by
an AI, keeping the audio and anonymous use for improving models are four separate consents, each with
its text version; only the first two are required. Audio is recorded only if the candidate said yes
**and** the product records (`SOHBAT_LIVEKIT_RECORDING`); the media layer's `recording_allowed` requires
every person present to have consented, and a finished recording whose consent has gone since is deleted
at once instead of being stored. No consent means no recorder, no row, no object. A live session starts
transcribing only after the interviewer and every participant confirmed (the candidate on their own
phone by an SMS link when in person). Revoking a grant in Core deletes the recording.
