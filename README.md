<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Sohbat" width="64" height="64"></p>

<h1 align="center">Sohbat</h1>

<p align="center"><strong>Ask a better question at the next interview</strong></p>

Sohbat gives interviewers a shared set of questions and criteria for each round. Use AI to prepare an interview kit, check the invitations and compare notes against the same evidence when the panel meets.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="13 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="122 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="82 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="7 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Sohbat workflow. Create an interview kit → Set up an interview round → Invite applicants" width="100%">
</picture>
</a>
</p>

**1** [Create an interview kit](docs/guide/en/features.md#topic-structured-kit) · **2** [Set up an interview round](docs/guide/en/features.md#topic-interview-round) · **3** [Invite applicants](docs/guide/en/features.md#topic-interview-invitations)

### Inside Sohbat

Give every conversation a clear question and a fair review. AI interviews from practice to hiring — practice with feedback, structured first interviews with evidence-based reports, and a human interview assistant.

[![Sohbat home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Run a structured support interview

Prepare a support interview with a published kit and a text round. Inspect instructions and the human alternative before inviting anyone. After the interview, compare the evidence with the published rubric.

**[Find a template by role, language and interview length, or start one from a role template.](docs/guide/en/features.md#topic-structured-kit)**

![Find a template by role, language and interview length, or start one from a role template.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-structured-kit.svg" alt="Create an interview kit" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Create an interview kit](docs/guide/en/features.md#topic-structured-kit) | Review every suggested question and remove any that ask about sensitive personal traits. |
| 2 | [Set up an interview round](docs/guide/en/features.md#topic-interview-round) | Confirm the locked kit version and question order before inviting anyone. |
| 3 | [Invite applicants](docs/guide/en/features.md#topic-interview-invitations) | Check the invitation list. After rotating a public link, verify the previous one has expired. |

**[Filter interview rounds and select a published scorecard for a new round.](docs/guide/en/features.md#topic-interview-round)**

![Filter interview rounds and select a published scorecard for a new round.](docs/images/workflow.png)

> [!TIP]
> **The scorecard points to evidence from this interview.** A recruiter can find round and kit metadata in workspace search. Open the interview with the proper role to review answers. Verify an assessment against the question and evidence before submitting it.

Workspace search exposes interview round and kit metadata to eligible recruiters. Open the source interview for protected material. Consent to record and access to interview evidence are separate decisions.

**[Check which candidates accepted an invitation to a web development interview.](docs/guide/en/features.md#topic-interview-invitations)**

![Check which candidates accepted an invitation to a web development interview.](docs/images/detail.png)

### Ask candidates comparable questions

Pick one competency, then add a question that asks for a specific example. Write down what would count as evidence before you invite anyone. Use the same starting questions for each person in the round.

**[Draft interview questions by competency and keep the wording in the question bank.](docs/guide/en/features.md#topic-question-bank)**

![Draft interview questions by competency and keep the wording in the question bank.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Sohbat" width="624"></p>

> [!NOTE]
> List open interview rounds in Sohbat with their titles and duration. Identify any missing fields. Do not retrieve candidate responses or send invitations.

Choose **Review open interviews** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. A recruiter can search permitted interview and kit metadata. Candidate answers, recordings and evaluation text stay out of workspace search. Review those materials only on the authorized record.

<details>
<summary>Trace the agent’s tool calls</summary>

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

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Sohbat AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> An interview transcript can contain private details. Keep evidence inside the authorized round and share only the parts needed for the scorecard.

**[Prepare one invitation or review a CSV list for the whole round.](docs/guide/en/features.md#topic-interview-invitations)**

![Prepare one invitation or review a CSV list for the whole round.](docs/images/context.png)

## System design

Sohbat links a question kit to rounds and interview records. Confirm recording consent and offer a human alternative when needed. Combine available rounds with Vaght event types and Tavan assessments through Core. Confirm the correct kit version before using a booking link.

[![Sohbat system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Interviewer"] --> W["Interview kit and round"]
  W --> P["Sohbat API"]
  P --> C["Evidence and rubric"]
  C --> S[("A structured evaluation")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Interviews"]
```

</details>

**122 documented HTTP operations** · **82 MCP tools** · **2 guided workflows** · **13 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. Check the interview room and recruiter panel separately. Development uses isolated identity unless the platform mode is configured for Core. Use a synthetic rehearsal and verify microphone consent before recording anything.

```bash
set -eu
make dev
```

Open [the development site](http://localhost:3800). Reserve the published host ports `3800`, `3810`, `8800` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web room api conductor evaluator
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Sohbat Helm chart and 7 workloads" width="624"></p>

The [sohbat chart](deploy/helm/sohbat/Chart.yaml) describes 7 application components. Inspect its [values](deploy/helm/sohbat/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/sohbat
helm dependency build "$chart" --skip-refresh
helm lint "$chart"
preview=$(mktemp)
helm template sohbat "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 2 | 100m | 192Mi | HPA 2–8 |
| `components.room` | Yes | 3 | 100m | 160Mi | HPA 3–20 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.relay` | Yes | 1 | 50m | 160Mi | Off |
| `components.consumer` | Yes | 1 | 100m | 192Mi | KEDA 1–4 |
| `components.conductor` | Yes | 2 | 500m | 512Mi | KEDA 2–30 |
| `components.evaluator` | Yes | 2 | 250m | 384Mi | KEDA 2–12 |

At the chart minimum, 14 application pods request 2.9 CPU cores and 3,776 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Follow one round from room access through the conductor and evaluator. Compare completion time with report readiness. Limit workspace search to authorized round and kit metadata while media and answers remain in the interview service.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the sohbat chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **64 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/sohbat/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Sohbat, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Sohbat interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
