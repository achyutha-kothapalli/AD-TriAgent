# RelateDB provenance graph backend

## Purpose and safety boundary

The provenance graph records how deterministic evidence, expert input, rule
candidates, regression tests, and system-owner approvals relate to one another.
It is **not** a safety-decision engine. Deterministic telemetry still selects the
preliminary failure family, retrieval remains advisory, and only a system owner
may activate a passing candidate rule.

The application has two independent graph implementations behind
`KnowledgeGraphRepository`:

| Backend | Configuration | Store | Intended use |
| --- | --- | --- |
| NetworkX + JSON | `GRAPH_BACKEND=networkx` (default) | `data/runtime/rule_graph.json` | Portable POC baseline |
| RelateDB | `GRAPH_BACKEND=relate` | `data/runtime/relate_graph/` | Embedded-Cypher candidate |

Exactly one backend is selected for a running application. The app does not
dual-write, because two independently writable provenance stores could diverge.
Generated MetaDrive scenario JSON and the JSON case projection are deliberately
outside this migration; they are not the provenance graph.

## Model

The RelateDB adapter uses parameterized Cypher only. It creates a `GraphEntity`
node-key constraint and a rule-family/status index. Its stable nodes and edges
mirror the existing baseline:

```text
(Scenario)-[:HAS_CASE]->(DisengagementCase)-[:HAS_DECISION]->(TriageDecision)
(Evidence)-[:SUPPORTS]->(TriageDecision)
(Collaborator)-[:AUTHORED]->(Comment)-[:COMMENTS_ON]->(DisengagementCase)
(Comment)-[:PROPOSES]->(RuleVersion)-[:DERIVED_FROM]->(DisengagementCase)
```

Node IDs, relationship types, and Cypher clauses are controlled by the server.
Neither user text nor LLM output is interpolated into Cypher. The LangGraph
workflow can call repository methods such as `active_rules_for`; it cannot issue
arbitrary graph writes.

## Local use

RelateDB is included in the backend dependencies as `relate-db` (Python import:
`relate`). In the D: test checkout, run the focused backend parity suite:

```powershell
cd D:\Files\Triagent\Triage_Agent_clean\backend
$env:GRAPH_BACKEND = "relate"
$env:RELATE_GRAPH_PATH = "data/runtime/relate_graph"
uv sync --extra dev --python 3.12 --link-mode copy
uv run --python 3.12 pytest tests/test_graph_backends.py -q
```

The test suite exercises both implementations and compares canonical node and
edge projections. A missing native RelateDB installation skips only RelateDB
tests; it does not hide a NetworkX regression.

## Explicit migration

Migration is operator-invoked, idempotent, and never clears either store. Stop
the backend before migrating so the source JSON graph is stable:

```powershell
cd backend
uv run --python 3.12 python -m app.graph.migrate `
  --source ../data/runtime/rule_graph.json `
  --destination ../data/runtime/relate_graph
```

The command imports every node and relationship, then compares canonical source
and destination snapshots. It exits with an error if their content differs.
Keep the JSON source until the migration has been independently reviewed.

## Deployment boundary

RelateDB is an embedded database: the POC supports one writable application
process per store path. Do not start Uvicorn with multiple workers or deploy
multiple replicas against the same `RELATE_GRAPH_PATH`. A future multi-worker or
multi-replica deployment needs a client/server graph service or a different
shared persistence design.

For the current single-process deployment, persist `data/runtime/relate_graph/`
on the same managed runtime volume as case state and LangGraph checkpoints. Back
up or copy the directory only while the writer process is stopped.

See the [RelateDB Python guide](https://relatedb.ai/docs/guides/embed/python/)
and [RelateDB concurrency limits](https://relatedb.ai/docs/concepts/transactions-and-concurrency/)
for the embedded engine's connection and storage model.
