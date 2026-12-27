# Evaluation and observability

AD-TriAgent evaluates the deterministic failure-family router separately from its
LLM explanation. This separation is intentional: a model-generated explanation
cannot change a route, establish root cause, declare compliance, or activate a
rule.

## Deterministic routing evaluation

The evaluator accepts a replay corpus and an explicit, versioned label manifest.
Without `--labels`, it uses the controlled labels emitted by the synthetic
MetaDrive generator. That mode is useful for regression testing, but it is not a
claim of real-world performance. Use an independently reviewed label manifest for
any customer-pilot or release decision.

```powershell
cd backend
uv run --python 3.12 python -m app.evaluation `
  --input ../data/generated `
  --output ../data/runtime/evaluations/latest.json
```

For human-reviewed labels, pass a JSON manifest:

```json
{
  "dataset_name": "reviewed-disengagements",
  "dataset_version": "2026-12-17",
  "label_source": "human_review",
  "labels": [
    {
      "scenario_id": "scenario-001",
      "primary_family": "perception_localization",
      "reviewer_id": "reviewer-17"
    }
  ]
}
```

```powershell
uv run --python 3.12 python -m app.evaluation `
  --input ../data/generated `
  --labels ../data/labels/reviewed-v1.json `
  --output ../data/runtime/evaluations/reviewed-v1.json
```

The result includes:

- a content hash of the scenario corpus, a label hash, and a combined dataset
  hash, so a reported metric can be tied to exact inputs;
- a five-family confusion matrix, per-family support, precision, recall, false
  positives, and false negatives;
- Wilson 95% binomial confidence intervals for aggregate accuracy and per-family
  precision/recall;
- Brier score, five-bin expected calibration error, and calibration-bin counts
  for deterministic route confidence; and
- the invariant safety result: 100% of scored cases require human review and
  zero rules are activated automatically.

`false_positive` means the deterministic router predicted a family other than the
expected dataset label. Small supports create wide confidence intervals; they are
useful to expose uncertainty, not to justify a release. A real label set should
also record its review protocol and inter-reviewer disagreement outside of the
runtime report.

## Narrative judge

The optional LLM-as-judge evaluator is a **separate, offline benchmark** for
narrative quality. It scores only evidence faithfulness, whether the advisory
boundary was preserved, and usefulness of investigation directions. It accepts a
versioned candidate manifest containing the narrative, the deterministic evidence,
approved retrieved passages, and optional blinded human scores. It reports a
content hash, average judge scores, per-candidate constrained flags, mean absolute
error, exact agreement against human labels, and Wilson 95% confidence intervals
for agreement.

```powershell
cd backend
uv run --python 3.12 python -m app.narrative_evaluation `
  --input ../data/evaluations/narrative-candidates-v1.json `
  --output ../data/runtime/evaluations/narrative-v1.json
```

### Optional calibrated quality gate

A versioned policy can make the offline explanation-quality decision reproducible:

```powershell
uv run --python 3.12 python -m app.narrative_evaluation `
  --input ../data/evaluations/narrative-candidates-v1.json `
  --policy app/knowledge/benchmarks/narrative-quality-policy-v1.json `
  --require-quality-gate `
  --output ../data/runtime/evaluations/narrative-v1.json
```

The report includes `passed`, `failed`, or `not_evaluable`. `not_evaluable` is
returned when the policy's minimum reviewed sample size has not been met; it is not
silently treated as a pass. With `--require-quality-gate`, the command writes its
report and then exits nonzero unless the policy passes, making it usable in a
prompt/model-change pipeline. The bundled policy requires 30 human-labeled
candidates and is an example operating policy, not evidence that the POC has met
that bar or that a vehicle system is safe to release.

It requires server-side `LLM_API_KEY` and `LLM_MODEL`, but it does not require
`LLM_ENABLED=true`: production triage may keep narrative generation disabled while
an approved offline evaluation operator runs this benchmark. Do not submit real
vehicle data, personal data, or unapproved passages to an external model. The
module is not imported by FastAPI or the LangGraph workflow and cannot influence
routing, root-cause findings, rule mining, approval, or case status.
The quality gate governs only whether an LLM explanation configuration has enough
human-calibrated evaluation evidence; it is never a vehicle, safety, compliance,
or operational release gate.

## Retrieval benchmark

The RAG layer has a separate versioned benchmark for reviewer-written questions,
relevant approved-document/passage labels, citation integrity, and abstention.
Run `python -m app.retrieval_evaluation` with `--backend tfidf` or `--backend
qdrant`; see [RAG evaluation](rag.md#retrieval-evaluation) for the command,
metrics, corpus-compatibility rule, and the small-fixture limitation. Retrieval
scores are advisory engineering quality evidence only and cannot change triage.

## Runtime observability

Every LangGraph node appends a compact event to
`data/runtime/workflow_events.jsonl`: scenario ID, node name, success/error
outcome, duration, and an allow-listed subset of non-sensitive metadata such as
LLM/fallback source and retrieval-degradation reason. Query the local summary at `GET /api/observability/summary`;
it requires `audit:read` when OIDC is enabled. The summary reports per-node run
count, error rate, average/p50/p95 duration, malformed-event count, and SLO
alerts. Configure its local alert thresholds with
`OBSERVABILITY_P95_LATENCY_SLO_MS` and `OBSERVABILITY_ERROR_RATE_SLO`; alerts are
visible to an owner and never block or automate triage.

When `MLFLOW_ENABLED=true`, the workflow also has an optional MLflow trace view.
By default it stores redacted case and node metadata in the SQLite database
`data/runtime/mlflow.db`; set `MLFLOW_TRACKING_URI` to use a managed server. Keep
`MLFLOW_LANGCHAIN_AUTOLOG=false` unless prompt/response capture has been approved.

This is deliberately a POC-scale observability layer. A production deployment
would export approved event fields to an approved telemetry service, apply
retention/access controls for vehicle data, define SLO thresholds, and alert on
breaches.

## Cloud log events

The cloud workload contract sets `OBSERVABILITY_STDOUT_ENABLED=true`. Each
workflow node emits an additional JSON line to container stdout with node,
outcome, duration, retrieved-source count, narrative source and a retrieval
degradation flag. It omits scenario IDs, raw telemetry, prompts, model output,
comments, and error messages. Local JSONL recording and its summary remain
separate. Set the option to `false` to disable cloud log events.

Container Apps can forward console output to its configured Log Analytics
workspace; ECS forwards container stdout to its CloudWatch log group. Confirm the
actual table, stream and field names in the deployed environment. Example KQL
for a workspace using the legacy Container Apps console table:

```kusto
ContainerAppConsoleLogs_CL
| extend event = parse_json(Log_s)
| where event.event_type == "triage_workflow_node"
| summarize runs=count(), errors=countif(event.outcome == "error"),
    p95_ms=percentile(todouble(event.duration_ms), 95) by bin(TimeGenerated, 5m), tostring(event.node)
```

Example CloudWatch Logs Insights query against the backend log group:

```text
fields @timestamp, node, outcome, duration_ms, guidance_degraded
| filter event_type = "triage_workflow_node"
| stats count(*) as runs, pct(duration_ms, 95) as p95_ms by bin(5m), node, outcome
```

These are investigation examples, not deployed dashboards or alert policies.
Validate field extraction in the actual account, set retention and access limits,
choose minimum sample counts and time windows, and add provider-specific alerts
before relying on them operationally. No model token or cost metric is currently
emitted; do not infer model spend from narrative counts.
