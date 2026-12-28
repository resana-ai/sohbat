# 0006 — One schema with row-level security and explicit system sessions

Status: accepted.

Decision: every tenant table has `ENABLE` and `FORCE ROW LEVEL SECURITY` on `tenant_id`; request
sessions `SET LOCAL app.tenant_id`; the app role is not a superuser. A person's practice uses their
user id as tenant, so one person can never read another's. Resana's own practice kits live in tenant
`sohbat`, readable by every tenant and writable by none. Cross-tenant work (the relay, consumers, jobs,
the conductor's internal endpoints, token lookups) uses `system_session`, which sets `app.bypass_rls`;
each use is listed in review. Public handlers resolve a link token first and then bind the tenant.

Consequences: a missing filter returns nothing instead of another organisation's rows. Tests connect as
the app role and prove it with raw SQL.
