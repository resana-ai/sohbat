# Retention and deletion

| What                                      | When it goes                                                                                                               | How                                |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ---------------------------------- |
| Practice audio                            | 24 h after the feedback (30 days if the person asked)                                                                      | hourly `delete_practice_audio`     |
| Interview recordings                      | `recording_retention_days` (30–180, default 90)                                                                            | nightly `apply_retention`, audited |
| Transcript, report, evidence, scores      | `report_retention_days` (90–730, default 365); a human's final scores and decision stay until the organisation's retention | nightly `apply_retention`          |
| A candidate's interview on request        | within 7 days of `POST /v1/me/interviews/{id}/deletion-requests`                                                           | `apply_retention`                  |
| Everything of a person                    | on `core.dsr.requested` (delete) or `core.user.deleted`; the result is reported to Core                                    | consumer                           |
| A recording after the consent was revoked | at once                                                                                                                    | `core.consent.revoked`             |
| A pasted job ad                           | with its practice session                                                                                                  | session end                        |

Check: `select count(*) from recordings where retention_until < now() and deleted_at is null;` must be 0 after the nightly run;
the S3 prefix `<tenant>/rec/` holds no object without a row.
