# Sohbat API availability

**Alert** `SohbatApiAvailability`: more than 0.1% of API requests answer 5xx over the window.

1. `kubectl -n sohbat get pods -l app.kubernetes.io/component=api`; look at restarts and `Ready`.
2. Logs (JSON): `kubectl logs deploy/sohbat-api | jq 'select(.status>=500)'`; the `trace_id` of a problem body is in the trace.
3. Probable causes, in order: Postgres unreachable (`/readyz` is 503; check the CloudNativePG cluster and the pooler), a Core
   outage (calls to Core answer `upstream-unavailable` 503: see [core-unavailable](core-unavailable.md)), a bad release
   (roll back: `helm rollback`; migrations are additive).
4. Candidates mid-interview are not lost: the conductor keeps the session in Valkey for two hours and the room resumes from the same question.
