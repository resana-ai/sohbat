# 0008 — The browser's speech until Core offers speech

Status: accepted. Needs: docs/integration-requests.md, request 1.

Decision: the room reads the interviewer's lines with `speechSynthesis` and listens with the browser's
recognition where it exists (marked "made by the browser" and never presented as a verified
transcript); both are optional, and typing is always complete. Every line is shown as text. The
reviewer sees which segments came from recognition and which from typing, and low-confidence ones are flagged.

Consequences: no synthetic voice is imitated or hidden; accessibility is the baseline, not a mode.
