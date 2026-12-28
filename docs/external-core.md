# Sohbat with external Core

Use `compose.external.yaml` by itself in Coolify or Docker Compose 2.24+. It starts the product, migration job and workers on an existing network. It includes no database, broker, identity server, provider keys or demo data.

1. Attach Core, PostgreSQL, Valkey, Kafka and the required proxy and product services to the existing private network `resana-production`. Set `CORE_INTERNAL_URL` to Core's reachable origin and `CORE_PUBLIC_URL` to its public issuer. Omit trailing slashes.
2. Load `deploy/resana/product.yaml` into Core. Set `SOHBAT_API_URL=http://sohbat-api:8000` and the matching public `SOHBAT_WEB_URL` in Core. Provision the `sohbat-api` client secret. AI requests go through Core.
3. Provide a PostgreSQL migration role and a restricted runtime role with table and sequence grants, no superuser or RLS bypass. Use `postgresql+asyncpg://` DSNs, a dedicated Valkey database and the Core Kafka bootstrap address. Generate independent high-entropy secrets of at least 32 bytes each.
4. Route the web origin to `sohbat-web:3000`. Restrict API traffic to the internal network except for explicitly required public routes. Block public access to internal service endpoints. Verify `/readyz`, sign-in and an authenticated product action before enabling traffic.

Point the additional room host at `sohbat-room:3000`. Compose supplies the panel's `SOHBAT_WEB_URL` to the room build as `NEXT_PUBLIC_APP_URL`. Next.js embeds this public origin in participant links. Rebuild the room if the panel changes origin. Use a private, encrypted S3 bucket, set `SOHBAT_S3_BUCKET` and `SOHBAT_S3_REGION` as appropriate. LiveKit, TURN, egress and transcription require separate configuration for both API and conductor. Without that configuration the room remains text-only. See [the cross-product contract](integration-requests.md) for the Vaght switches and optional event-to-kit map.

## Private network

Every service, including migration jobs, explicitly joins `resana-production` and advertises its product-prefixed service name as a DNS alias. Coolify reads the network name before environment interpolation. Use a literal name in the deployment YAML. For another installation, supply a second Compose file named `network.override.yaml` with the following content and replace `another-private-network` with the existing network name.

```yaml
networks:
  resana-production:
    name: another-private-network
    external: true
```

Load it after `compose.external.yaml` with `docker compose -f compose.external.yaml -f network.override.yaml`. If the deployment accepts one file, merge the override before providing that file to Coolify. Check that the API and migration job resolve the database host on the selected network and that Core can resolve `sohbat-api` on port 8000.

## Required settings

`.env.example` lists every setting. In production the API and the webs do not start with a value from the development files, and the webs also need an https address. Before a release, read [backup, restore and rollback](runbooks/backup-restore-rollback.md).

Set these as deployment environment variables through a secret manager. Optional product flags can be provided via `SOHBAT_EXTRA_ENV_FILE` to the API and every worker. Keep secrets outside the build context. See [configuration](configuration.md) for formats.

- `CORE_INTERNAL_URL`
- `CORE_PUBLIC_URL`
- `KAFKA_BOOTSTRAP`
- `SOHBAT_DATABASE_URL`
- `SOHBAT_MIGRATION_DATABASE_URL`
- `SOHBAT_PLATFORM_CLIENT_SECRET`
- `SOHBAT_REDIS_URL`
- `SOHBAT_ROOM_URL`
- `SOHBAT_S3_ACCESS_KEY`
- `SOHBAT_S3_ENDPOINT`
- `SOHBAT_S3_SECRET_KEY`
- `SOHBAT_SECRET_KEY`
- `SOHBAT_WEB_SESSION_SECRET`
- `SOHBAT_WEB_URL`

Database connections: the API opens at most `replicas x SOHBAT_WEB_WORKERS x (SOHBAT_DB_POOL_SIZE + SOHBAT_DB_MAX_OVERFLOW)` (15 for one replica with the defaults), and each background service at most 10. Keep the sum over all products that share a PostgreSQL server below its `max_connections`, with room for migrations and backups. Prefer more replicas to more `SOHBAT_WEB_WORKERS`: the metrics of `/metrics` belong to one process.

Validate the resolved file with `docker compose -f compose.external.yaml config --quiet`. Never print the fully interpolated configuration in logs.

## Technical questions with Tavan

Install Sohbat and Tavan for the same organisation in Core. Set `SOHBAT_TAVAN_ENABLED=true` and `TAVAN_API_URL` to Tavan's private API origin in Sohbat's external compose settings. For direct API deployment use `SOHBAT_TAVAN_URL` with the same value, without a version suffix. Configure the service secret for `sohbat-api` and load both updated manifests into Core. The browser receives only its own session credential.

On Tavan set `TAVAN_SOHBAT_ENABLED=true`. Provision a reviewed isolated execution worker, queue and limits before enabling `TAVAN_SANDBOX_MODE=queue`. The default off mode returns an unavailable response. Leave the interview integration off when no runner is available.

In an invited, live technical interview, confirm the disclosure and select the current question. The room offers an editor for Python, JavaScript, TypeScript, Go, Java, C++, PHP and SQL. The applicant can enter standard input, run their solution, inspect output, or copy code into their editable response. Only the run action sends code to Tavan. Including a solution in the interview response and submitting it are separate actions. Changing question resets the editor. Preview, practice and closed sessions cannot request runs.

Sohbat derives the room identifier from tenant, session and question. It uses a short-lived Core service token with audience `tavan` and scope `tavan.sandbox:write`. Tavan checks both installations against Core on every request. An unavailable worker, missing access or quota response leaves the draft available.

## Prompt deployment

The Python runtime image includes 8 [prompt templates](../prompts/sohbat/) under `/opt/prompts/sohbat`. The API registers these prompts with Core in HTTP mode, including when the Core product manifest is preloaded. A partial registration triggers a retry. Keep provider credentials, model routing, spend limits and masking in Core. The service uses its existing `core.ai:write` and `core.ai:use` grants.

## Review workflows in Copilot

Interview staff can review open interviews on `/org/interviews` and `/practice`. Candidates using practice alone see no hiring workflows.

External Compose sets `RESANA_COPILOT_URL` to the public Core URL followed by `/copilot`. Leave it unset for independent deployments. The workflow selector stays hidden without a configured endpoint and an active organization matching the session. Core rechecks membership and product permissions.

Choose `sohbat_interviews` for this product or `interview_kit` to review hosted Vaght appointments, open Sohbat interviews and active Tavan assessments in order. The optional `pipeline_insights` view covers 7, 30 or 90 days and requires Core model access for a summary. Opening the link prepares a review in a new tab. The user starts the workflow in Core.
