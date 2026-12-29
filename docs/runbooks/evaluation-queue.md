# Evaluation queue

**Alert** `SohbatEvaluatorJobs`: jobs are retrying or dead. Reports should be ready within 10 minutes, practice feedback within 5.

1. Queue: `select kind, status, count(*), max(attempts) from evaluation_jobs group by 1,2;` (as the owner role).
2. `error` of a job names the cause. `no model available (queue mode)` means the organisation chose to queue: nothing is wrong until Core's AI is back.
3. With `SOHBAT_EVALUATOR_FALLBACK=rules` (default) a missing model produces a _labelled, preliminary_ report; look at `reports.scoring_mode`.
4. A job after 5 attempts is `dead`: fix the cause, then `update evaluation_jobs set status='queued', attempts=0, next_attempt_at=now() where id=…`.
