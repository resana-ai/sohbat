# First session with Sohbat

Practice interviews and structured hiring interviews [Open the interactive guide](explore.html) from a checkout in your browser, or follow the workflow below against a private development environment. A separate Core issuer is required for a signed-in walkthrough.

## Install the locked dependencies

Run these commands in the repository root. Use Python 3.14 with `uv`, Node.js 22.12 or later and pnpm 10.28.0, GNU Make and Docker Compose with Watch support. Use a clean environment, synthetic people and private development storage. Keep live delivery destinations and provider credentials out of the demo.

```sh
make install
```

[The install target](../Makefile) resolves this repository's Python workspace with `uv sync --locked --all-packages` and its JavaScript workspace with `pnpm install --frozen-lockfile`. The [Python manifest](../pyproject.toml) and [Node manifest](../package.json) specify the toolchain. Reserve the ports below or run just one product stack at a time.

## Connect the sign-in service

Use a disposable Core instance registered with [the Sohbat manifest](../deploy/resana/product.yaml). Set `CORE_URL` to its browser origin and `CORE_INTERNAL_URL` to the same issuer's network endpoint for the containers. [Development Compose](../compose.yaml) defaults to `http://core.localhost:8080` and `http://host.docker.internal:8080`, respectively. Check the registered browser callbacks and the service client's private configuration before testing login.

```sh
make dev
```

| Address                        | Purpose                                          |
| ------------------------------ | ------------------------------------------------ |
| `http://localhost:3800`        | Practice, interview kits and evidence review     |
| `http://localhost:3810`        | Participant room opened through its private link |
| `http://localhost:8800/readyz` | API readiness                                    |

The default profile uses text. Starting a LiveKit development service with `COMPOSE_PROFILES=media make dev` adds transport only. Voice capture also needs explicit consent and configured media, TURN and transcription services. Camera and screen capture remain disabled.

## Trace an interview

```mermaid
sequenceDiagram
    participant H as Hiring team
    participant A as Sohbat API
    participant P as Room
    participant C as Conductor
    participant E as Evaluator
    H->>A: Publish a reviewed kit
    A-->>P: Open the assigned question set
    P->>A: Confirm consent and choose text
    A->>C: Start the structured interview
    C-->>P: Ask the next question
    P->>A: Save an answer
    A->>E: Request review after completion
    E-->>A: Report cited evidence and gaps
    H->>A: Record a human review
```

1. For a first independent exercise, go to Practice, select a role template and answer in text. Check that a saved answer and the practice history belong to the same person.
2. For a team exercise, create a draft kit and publish the reviewed revision. Open a test invitation in a separate browser context. Choose text and decline audio access. Confirm that the interview can continue.
3. Review an answer and its supporting quote. A reviewer should be able to identify where a score came from. Leave unsupported findings without a score.
4. When editing the kit in two tabs, reload the newer revision if publication reports a stale review. Reconcile the draft before publishing again.

## Check the assistant and room

Ask for available practice templates. The read tool `sohbat.list_practice_templates` does not start an interview. A team member can separately ask for draft questions, review changes and decide whether to publish. Consent and a candidate’s answers are personal actions.

If the panel works but a participant cannot enter, compare the room origin, callback and private invitation. Check [conductor capacity](runbooks/conductor-capacity.md) separately from authentication. Keep recordings in private encrypted storage when media is enabled.

## Verify and stop

In a second terminal, check the API readiness endpoint and open the product reference. The first request checks service readiness. The second checks the public documentation route.

```sh
curl -fsS http://localhost:8800/readyz
curl -fsS http://localhost:3800/reference/index.html -o /dev/null
```

Stop the foreground Watch session with Ctrl+C. To stop any remaining Compose services while retaining data, use `docker compose stop`. The Makefile's `make down` removes development volumes. Keep that reset separate from a normal stop.

## Connect to Resana

For a separately managed instance, follow [external Core](external-core.md). Register [the product manifest](../deploy/resana/product.yaml), set the service origins, provision the declared client and check the user's organization and scopes. Use [the configuration table](configuration.md) for environment variables. [Assistant actions](agent-actions.md) maps tools to HTTP operations and approval rules. Browse the [OpenAPI contract](../contracts/openapi/sohbat.json) for request and response shapes.

For media and scoring, read the [text-first transport decision](adr/0003-text-first-transport-livekit-behind-it.md) and [evidence requirements](adr/0004-evidence-or-nothing.md). [Runbooks](runbooks/README.md) cover recovery and service health.
