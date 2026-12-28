# 0010 — Thin events; audit entries over HTTP

Status: accepted.

Decision: events carry ids, statuses and times only (a `report.ready` event has no score, a
`session.completed` no text); the contracts forbid extra properties and Core's checker rejects personal
fields. Both kinds of output leave through one transactional outbox. The relay publishes events to
Kafka and sends audit entries (`report.viewed`, `media.played`, decisions, retention changes, deletions) to
Core's audit trail with a service call, retrying while Core is unreachable and dropping an entry Core
refuses for good; entries of a person's own space (practice) have no organisation trail.
