# Core unavailable

Sohbat depends on Resana Core v2 for sign-in, organisations and roles, messages, files, usage, audit and AI.

| Symptom                                  | Behaviour                                                                                                                        | Action                |
| ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| Sign-in fails                            | no new web sessions; existing sessions keep working until the token expires (15 min, refresh needs Core)                         | wait for Core         |
| `upstream-unavailable` 503 on org routes | role lookups are cached 60 s; beyond that organisation actions fail closed                                                       | wait; nothing is lost |
| Invitations stay `created`               | they are sent by the 15-minute job when messages work again                                                                      | none                  |
| Usage is not reported                    | `usage_ledger.reported_at` stays empty; the nightly job reports with idempotent keys                                             | none                  |
| Audit entries wait                       | the outbox keeps them and the relay retries                                                                                      | none                  |
| AI is down                               | follow-ups fall back to the next question; reports come from labelled rules (or wait, per org setting); kit drafting is disabled | none                  |

The candidate's interview never depends on Core once it has started: the session lives in Valkey and Postgres.
