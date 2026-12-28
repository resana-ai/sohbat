# Sohbat · AI agents

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/agents.md)

Prepare a support interview with a published kit and a text round. Inspect instructions and the human alternative before inviting anyone. After the interview, compare the evidence with the published rubric.

<p align="center"><img src="../figures/ai.svg" alt="Request, assistant and review" width="496"></p>

## Try this request

> List open interview rounds in Sohbat with their titles and duration. Identify any missing fields. Do not retrieve candidate responses or send invitations.

Open Copilot and check the active account, product and workspace. Choose a record you can inspect yourself. If several records match, identify the intended one before continuing.

![Sohbat](../../images/assistant-guide.png)

## Review open interviews

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Sohbat
    Person->>Run: sohbat_interviews
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_interviews
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

The diagram follows the published workflow definition. A free-form model request can choose a different route. Read the inputs and tool order below before starting.

A recruiter can search permitted interview and kit metadata. Candidate answers, recordings and evaluation text stay out of workspace search. Review those materials only on the authorized record.

A recruiter can find round and kit metadata in workspace search. Open the interview with the proper role to review answers. Verify an assessment against the question and evidence before submitting it.

## Registered workflows

### Check availability and assessment kits

`interview_kit` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `vaght.list_bookings`
2. `sohbat.list_interviews`
3. `tavan.list_assessments`

### Review open interviews

`sohbat_interviews` · `resana.hire_copilot` · Tool sequence

**Inputs** —

1. `sohbat.list_interviews`

## Access and effects

<p align="center"><img src="../figures/access.svg" alt="Consent, scopes and restrictions" width="496"></p>

The list below describes registered tools. Product installation, consent, delegated scopes and the current role determine what a particular assistant can use. Direct product access and assistant access are checked separately.

`critical` × 12 · `outward` × 13 · `read` × 38 · `write` × 19

For a proposed change, compare the destination, contents, subject and effect with the source. Decline a stale proposal. After approval, open the resulting record in the product. For external actions, check the separate delivery or acceptance receipt.

[Interface and permission inventory](interfaces.md)

## Connect a model in Core

Configure inference on the Core service. Supply the credential through the server's secret manager. Keep it out of the browser, repository, image and logs. Free routes depend on provider capacity and the models currently in its catalogue.

```dotenv
CORE_AI_FREE_MODELS_ONLY=true
CORE_AI_OPENROUTER_DATA_COLLECTION=deny
CORE_AI_TRACE_CONTENT=false
```

For OpenRouter, provide `CORE_AI_OPENROUTER_API_KEY` on the server. Use a synthetic record and inspect the selected route, usage, cost, result and run identifier. A guided workflow may complete entirely through tools. Look for the actual inference receipt to confirm a model call.

## When a run stops

| Symptom | Next check |
| --- | --- |
| Tool unavailable | Check installation, account, scope and consent in that order. |
| Waiting for a decision | Inspect the revision, the eligible reviewer and required votes. |
| Incomplete model response | Keep the original draft. Inspect the finish reason and route capacity. |
| Unknown outcome after retry | Read the run history and target record before submitting another change. |

Follow one round from room access through the conductor and evaluator. Compare completion time with report readiness. Limit workspace search to authorized round and kit metadata while media and answers remain in the interview service.

[Introduction](index.md) · [Features](features.md) · **AI agents** · [Interfaces](interfaces.md) · [Deployment](deployment.md)
