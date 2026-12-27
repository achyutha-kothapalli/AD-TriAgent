# Autonomous Driving Triage Agent

An evidence-first decision-support workflow for reviewing autonomous-driving
disengagements. Each case contains a locked **-10 s to +5 s** window around the
disengagement, expert collaboration, and versioned rule mining in a knowledge graph.

> This is a decision-support prototype using synthetic data. It is not a vehicle-control system and does not approve safety-critical operational decisions autonomously.

## What is included

- A generator that creates 30 synthetic scenario cases by driving procedural roads in MetaDrive.
- Five decision families: safety conflict, perception/localization/map, prediction/interaction, planning/control/compliance, and ODD/platform/handover.
- A LangGraph triage workflow: deterministic evidence, active-rule retrieval, retrieval-grounded investigation guidance, a bounded supervisor/specialist subgraph that prepares shared expert briefs, a constrained structured-output LLM explanation, and a persisted human-review gate.
- Two retrieval backends: a transparent local TF-IDF baseline and optional Qdrant dense-vector retrieval with source-family metadata filters.
- Reproducible routing, narrative, and RAG retrieval evaluation with per-node workflow telemetry, with no automatic rule activation.
- FastAPI endpoints for triage cases, cursor-paginated operational case queries, comments, rule candidates, testing, and owner approval.
- A React case room with a browser-native top-down replay, evidence cards, collaboration timeline, and rule review panel.
- Selectable provenance-graph backends: the portable NetworkX + JSON baseline or an embedded RelateDB/Cypher implementation.
- Selectable case persistence: JSON for the no-infrastructure demo or a PostgreSQL JSONB document envelope with Alembic migrations. LangGraph checkpoints separately support SQLite or PostgreSQL.
- Profile-controlled customer telemetry intake with explicit event-window/data-quality gates and a runtime ingestion overlay.
- Optional Slack notifications for durable case updates.

## Architecture

```text
MetaDrive generator -> scenario JSON -> LangGraph triage workflow -> human-review gate
                                             |            |              |
React case room <----- FastAPI <----- expert comments     |              v
Slack <-------------------- notification outbox ----------+  NetworkX JSON / RelateDB graph
```

The browser uses its own Canvas replay of the MetaDrive-generated tracks, avoiding a graphical simulator dependency during a live demo. The source trajectories and scene metadata still originate from MetaDrive. An optional renderer script can be added later for recorded simulator video.

## Quick start

### Prerequisites

- [uv](https://docs.astral.sh/uv/) with **CPython 3.12** for local Windows work
- Node.js 20 or newer
- A MetaDrive-compatible Python environment (the backend resolves the official MetaDrive Git repository)

Copy `.env.example` to `.env`, then run the following from separate terminals. `uv` is the recommended path because it resolves the official MetaDrive repository and its simulator dependencies.

> On Windows, install and explicitly use Python 3.12. MetaDrive pulls
> `pygame==2.6.1`; Python 3.14 has no compatible locked pygame wheel and can cause
> uv to attempt a failing source build with a `distutils.msvccompiler` error.

```powershell
uv python install 3.12
cd backend
$env:UV_LINK_MODE = "copy"
uv sync --extra dev --python 3.12 --link-mode copy
uv run --python 3.12 python -m app.scenarios.generate --count 30 --output ../data/generated
uv run --python 3.12 uvicorn app.main:app --reload --port 8000
```

On first generation, MetaDrive downloads its official simulator assets. Keep the generated `data/generated/` corpus local; it is deterministic and intentionally ignored by Git.

```powershell
cd frontend
pnpm install
pnpm run dev
```

Open `http://localhost:5173`. The API docs are at `http://localhost:8000/docs`.

### Docker demo

After generating the corpus, run `docker compose up --build` from the repository
root. This starts a production-shaped FastAPI backend and static frontend at the
same local URLs. See the [deployment guide](docs/deployment.md) for environment and
hosting details.

### Optional local Kubernetes reference

The project also provides a single-backend Kubernetes/Kustomize deployment for
a local kind cluster. See the [Kubernetes guide](docs/kubernetes.md) for corpus
seeding, probes and single-writer limitations.

### Optional AWS or Azure deployment reference

The repository includes separate Terraform roots for an AWS ECS/Fargate or Azure
Container Apps deployment. Select one cloud per environment; the design is
portable, not active-active multi-cloud. Both roots enforce the current
single-backend-replica limit and keep credentials out of Terraform state.

See the [infrastructure guide](infra/README.md) and [cloud capability map](docs/multi-cloud-deployment.md).
The [reference architecture](docs/reference-architecture.md) and [operations runbook](docs/operations-runbook.md)
capture decision boundaries, design standards, and deployment checks.

## Scenario corpus

The generator uses `MetaDriveEnv` to produce the road geometry and live vehicle tracks. It saves a compact browser replay format plus MetaDrive provenance (`seed`, map pattern, sampling rate, and generator version). Controlled fault overlays provide known labels and measurable telemetry patterns for the five triage families.

The committed repository contains no generated scenarios by default. This keeps the repository small and lets a demo corpus be reproduced with the deterministic generator command above.

## Optional notifications

The app runs in local-demo mode until credentials are provided.

- `SLACK_WEBHOOK_URL` mirrors important case events to a configured triage channel.
- `LLM_*` configures the server-side LangChain model provider: direct OpenAI, an OpenAI-compatible gateway, or Azure OpenAI. See [model-provider configuration](docs/model-providers.md).
- `RAG_*` configures the local, licence-aware chunked-document retriever. It requires
  no key; its cited passages suggest investigation directions but cannot change a
  decision.

Secrets belong only in `.env`; do not commit them.

See [RAG implementation and source policy](docs/rag.md) for the curated corpus,
licence safeguards, and evaluation plan.
See [LLM input/output safeguards](docs/llm-safety.md) for the allow-listed prompt
context, structured narrative contract, and fallback boundary.

### Optional Qdrant vector retrieval

The default `RAG_BACKEND=tfidf` works with no model download or service. To use
the vector backend locally, set `RAG_BACKEND=qdrant` and leave `QDRANT_URL` blank.
The first startup downloads the configured FastEmbed model and stores the local
Qdrant collection under `data/runtime/qdrant`.

To use a Docker Qdrant service instead, set `RAG_BACKEND=qdrant` and start:

```powershell
docker compose --profile vector up --build
```

Inside Compose, the backend uses `http://qdrant:6333`. For a managed instance,
set `QDRANT_URL` and `QDRANT_API_KEY` as deployment secrets. The active backend
and collection are exposed through `/api/investigation-sources`.

### Optional RelateDB provenance graph

The default `GRAPH_BACKEND=networkx` preserves the portable NetworkX + JSON
baseline. Set `GRAPH_BACKEND=relate` to use the embedded RelateDB/Cypher graph at
`RELATE_GRAPH_PATH=data/runtime/relate_graph`. This is a standalone implementation
behind the same application contract—not a live mirror of the NetworkX graph.

RelateDB is appropriate for this single-process POC. Do not run multiple FastAPI
workers or replicas against the same store. The [RelateDB graph guide](docs/relate-graph.md)
documents backend parity tests and the explicit, verified JSON-graph migration.

### Optional PostgreSQL case persistence

The default `CASE_STORE_BACKEND=json` retains the zero-infrastructure local demo.
Set `CASE_STORE_BACKEND=postgresql` with a server-only
`DATABASE_URL=postgresql+psycopg://...`, then run the Alembic migration before
starting the backend. PostgreSQL makes case documents durable and queryable; it
does not yet remove the single-backend-replica constraint imposed by the SQLite
LangGraph checkpoint and optional embedded RelateDB graph. See the
[PostgreSQL persistence guide](docs/persistence.md).

### Optional OIDC access control and audit trail

`AUTH_MODE=disabled` is intentionally the local synthetic-demo default. Set
`AUTH_MODE=oidc` to validate browser bearer tokens against an issuer, audience,
and JWKS, then map token roles to server-enforced reviewer and system-owner
permissions. The React client uses PKCE and contains no client secret. Every
decision-changing action is recorded in the selected audit store. See the
[authentication and audit guide](docs/authentication-and-audit.md).

### Human decision boundary

The system accelerates investigation and preserves shared context; it never turns an AI suggestion into a safety decision by itself. LangGraph persists the case in `awaiting_human_review` after extracting evidence and assigning reviewers. The system owner approves rule activation only after a passing regression test, while every expert comment, candidate rule, test result, and approval is retained as case provenance in the selected graph backend.

## Quality checks

GitHub Actions runs the locked backend lint/test suite and the frontend type/build
suite on pushes and pull requests targeting `main`, `develop`, or `production`.
The workflow is the authoritative clean-Linux validation when a developer machine
cannot load MetaDrive/Panda3D because of local application-control policy.

```powershell
cd backend
uv run pytest
uv run ruff check .
```

```powershell
cd frontend
pnpm run check
pnpm run build
```

See [evaluation and observability](docs/evaluation.md) for the corpus-evaluation command and the metrics it reports.

### Optional MLflow tracing

Set `MLFLOW_ENABLED=true` to store local MLflow traces in the supported SQLite
database `data/runtime/mlflow.db` by default, or point `MLFLOW_TRACKING_URI` at a
managed MLflow server. Default traces record only case/node metadata, durations,
outcomes, and retrieval status. `MLFLOW_LANGCHAIN_AUTOLOG=true` additionally enables MLflow
LangChain/LangGraph auto-tracing and may capture prompts and responses, so use it
only with approved synthetic or properly redacted data.

## Customer-pilot readiness

The repository includes versioned example mappings for an urban delivery fleet and a
highway-pilot review feed. The [data contract](docs/data-contract.md),
[customer-pilot pack](docs/customer-pilot.md), and [engineering decision log](docs/decision-log.md)
show how to take this POC from discovery through a read-only pilot without claiming
that synthetic results are production safety validation.

## License

Copyright © 2026 Achyutha Kothapalli. This project is licensed under the
[Creative Commons Attribution-NonCommercial 4.0 International License](LICENSE)
(CC BY-NC 4.0). Commercial use is not permitted.

