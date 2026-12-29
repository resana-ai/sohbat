# Sohbat API latency

**Alert** `SohbatApiLatency`: fewer than 99% of requests finish within 500 ms.

1. Which route? `histogram_quantile(0.99, sum by (le, http_route) (rate(http_server_request_duration_seconds_bucket{service="sohbat-api"}[5m])))`.
2. Slow calls to Core (authorization checks are cached 60 s; a cold cache after a deploy is normal for a minute).
3. Slow SQL: look for sequential scans on `transcript_segments` or `sessions`; the indexes are in the first migration.
4. Scale: the HPA follows CPU; raise `components.api.autoscaling.maxReplicas` if CPU is the limit.
