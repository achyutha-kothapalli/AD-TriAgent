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

## Narrative judge design

LLM-as-judge is planned as a **separate, opt-in offline benchmark** for narrative
quality. It will score only evidence faithfulness, whether the advisory boundary
was preserved, and usefulness of suggested investigation directions. Its inputs
will be a versioned candidate set plus blinded human labels; results will report
agreement and calibration against those labels. It will never be called from the
triage route and it cannot influence routing, root-cause findings, rule mining,
approval, or case status.

## Runtime observability

Every LangGraph node appends a compact event to
`data/runtime/workflow_events.jsonl`: scenario ID, node name, success/error
outcome, duration, and an allow-listed subset of non-sensitive metadata such as
LLM/fallback source. Query the local summary at `GET /api/observability/summary`;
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
