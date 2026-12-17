# Architecture

## Trust boundary

FastAPI owns scenario data, numerical evidence extraction, case state, optional
outbound Slack notifications, and server-side authorization. Case state uses the
local JSON store by default or an opt-in PostgreSQL JSONB document envelope. The
React browser receives replay data and approved public case state; it never
receives LLM-provider, database, notification, or OIDC client-secret credentials.

`app.main` is the composition root only. HTTP routes are grouped under `app.api`
(`scenarios`, `cases`, `rules`, and `health`), while the Pydantic models in
`app.models` define external request/response contracts. This is a deliberate
handoff seam: a route change should not require editing workflow construction.

## Data flow

1. `app.scenarios.generate` drives a procedural `MetaDriveEnv` for each deterministic seed.
2. The generator writes a 150-frame, 10 Hz replay document with a disengagement anchor at frame 100.
3. An optional authenticated customer-ingestion route applies a server-owned profile, validates the full event window and deterministic metrics, writes only quality-eligible scenarios to a runtime overlay, and records a redacted audit event.
4. A LangGraph workflow invokes the evidence extractor, retrieves active rules and licence-aware investigation documents, then invokes a bounded supervisor/specialist investigation subgraph before assigning the relevant human-expert route and setting a case-level `awaiting_human_review` gate. Primary routing favours category-specific diagnostics over incidental simulation dynamics; TTC and jerk remain evidence and may be contributing safety signals.
5. The default local TF-IDF retriever, or an optional Qdrant dense-vector retriever with approved-document, corpus-version, and failure-family metadata filters, provides cited document passages from an allow-listed corpus of project-authored review guides. A Qdrant outage degrades to the approved local corpus or an explicit no-guidance state; it never blocks deterministic routing. A LangChain provider seam supports direct OpenAI, an OpenAI-compatible gateway, or Azure OpenAI for an optional explanation. The model receives only allow-listed deterministic evidence and approved retrieval content, and a schema/citation validator rejects unsupported output before it reaches a case. It may not overwrite numerical evidence, change the route, establish a root cause, or activate a rule.
6. In OIDC mode, FastAPI validates the bearer token and applies role permissions
   before a collaborator can make a state-changing request.
7. Comments create provenance-linked candidate rules in the selected provenance graph backend.
8. A candidate is tested on the corpus, then only a system owner may activate a passing rule.
9. The application appends a redacted identity-bound audit event for authorization
   denials and successful human actions.

## Agent workflow

The production triage endpoint executes this checkpointed LangGraph path:

```text
extract evidence -> retrieve active rules -> retrieve investigation guidance -> coordinate expert investigation -> assign expert route
       -> draft explanation -> awaiting human review -> persist case -> record graph provenance
```

`ExpertInvestigationGraph` is a nested LangGraph supervisor/sub-agent pattern. Its
supervisor selects the primary failure-family specialist and any deterministic
contributing-family specialists. The five named specialist nodes prepare only an
evidence focus, investigation questions, and approved retrieval-source IDs from
the shared triage context. They cannot modify the primary family, review route,
numerical evidence, root-cause finding, or rule lifecycle. The React case room
labels these outputs as advisory task preparation, while the route remains human
review plus system-owner governance. See [expert investigation subgraph](expert-investigation.md).

The graph state is server-authoritative and keyed by scenario ID. The POC uses a
durable SQLite LangGraph checkpointer, which survives a local backend restart. An
opt-in PostgreSQL case store makes case documents durable and queryable, but does
not change this checkpointer. A production deployment should replace the
checkpointer with a PostgreSQL-compatible implementation before scaling across
workers or storing sensitive operational data.

See [retrieval-grounded investigation guidance](rag.md) for the source policy,
implementation, and evaluation plan.

## Selectable provenance graph

`KnowledgeGraphRepository` isolates triage and rule-lifecycle code from graph
persistence. `GRAPH_BACKEND=networkx` is the default `NetworkX.MultiDiGraph`
baseline persisted at `data/runtime/rule_graph.json`. `GRAPH_BACKEND=relate`
selects a parallel RelateDB directory store at `data/runtime/relate_graph/`.

Both implementations preserve the same nodes—scenarios, cases, evidence,
decisions, collaborators, comments, and rule versions—and edges such as
`SUPPORTS`, `AUTHORED`, `PROPOSES`, and `DERIVED_FROM`. The backend is selected
once at startup; normal operation never dual-writes. See [RelateDB graph backend](relate-graph.md)
for migration, contract testing, and the single-process deployment boundary.

## Notification adapter

The local activity timeline is the source of truth. Slack is a best-effort mirror, so a transient external outage cannot erase case provenance. Configure it only with an approved webhook URL.

## OIDC authorization and audit

Local disabled-auth mode is limited to the synthetic demo. OIDC mode validates
issuer, audience, JWKS signature, and supported JWT algorithms on the server, then
maps the role claim to centralized permissions. Client payloads cannot claim the
system-owner role or impersonate a real reviewer. JSON deployments append audit
events to a local JSONL file; PostgreSQL deployments use the `triage_audit_events`
table. See [authentication and audit](authentication-and-audit.md) for role mapping,
retention boundaries, and deployment configuration.

## Optional MLflow tracing

`MLflowTracer` creates a redacted root span for a triage case and nested spans for
each LangGraph node. It records identifiers, node outcome, duration, retrieval
status, family, severity, and review status—not raw vehicle telemetry, comments,
or LLM messages. LangChain/LangGraph auto-tracing is separately opt-in because it
may capture prompts and responses. The existing JSONL observer remains the local
always-on POC telemetry source.
