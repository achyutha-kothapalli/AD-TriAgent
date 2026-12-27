# Module ownership and change impact

This map lets a contributor or coding agent make a focused change without reading
the entire repository. It is an impact guide, not a replacement for the safety
boundaries in [architecture.md](architecture.md).

| Change area | Primary owner | Also inspect | Minimum validation |
| --- | --- | --- | --- |
| Metric/evidence routing | `services/evidence.py` | `models.py`, `workflows/triage.py`, `tests/test_evidence.py`, `tests/test_evaluation.py` | evidence and evaluation tests |
| Evaluation and observability | `evaluation.py`, `narrative_evaluation.py`, `retrieval_evaluation.py`, `knowledge/benchmarks/`, `services/observability.py` | `models.py`, `config.py`, `api/health.py`, `docs/evaluation.md`, `docs/rag.md`, `tests/test_evaluation.py`, `tests/test_narrative_evaluation.py`, `tests/test_retrieval_evaluation.py`, `tests/test_observability.py` | evaluation and observer tests; inspect report schema/SLO boundary and keep quality gates offline-only |
| LangGraph node/route | `workflows/triage.py`, `workflows/expert_investigation.py` | `main.py`, `models.py`, `services/observability.py`, `services/mlflow_tracing.py`, `tests/test_case_workflow.py`, `tests/test_expert_investigation.py` | workflow/subgraph tests plus trace assertions |
| RAG corpus/retrieval | `services/retrieval.py`, `knowledge/documents/`, `knowledge/benchmarks/` | `docs/rag.md`, `retrieval_evaluation.py`, `services/narrator.py`, frontend guidance component, `tests/test_retrieval.py`, `tests/test_retrieval_evaluation.py` | lexical, Qdrant, degradation/fallback, and benchmark tests |
| Model-provider integration | `llm.py`, `config.py`, `services/narrator.py`, `services/narrative_contract.py` | `models.py`, `workflows/triage.py`, `.env.example`, `docs/model-providers.md`, `docs/llm-safety.md`, `tests/test_llm.py`, `tests/test_narrator.py`, `tests/test_narrative_contract.py` | provider construction, prompt-boundary, structured-output, and configuration-validation tests; never use real credentials in tests |
| Customer telemetry mapping | `integrations/telemetry_adapter.py`, `services/telemetry_ingestion.py`, `api/ingestion.py` | `models.py`, `scenarios/repository.py`, `config.py`, `customer_profiles/`, `docs/data-contract.md` | adapter and ingestion tests for profile validation, quality gate, overlay persistence, and unsafe IDs |
| Rule lifecycle / provenance graph | `services/rules.py`, `graph/contracts.py`, `graph/store.py`, `graph/relate_store.py` | graph factory, case service, review routes, `tests/test_graph_backends.py`, `tests/test_case_workflow.py` | backend parity plus rule proposal, test, approval flow |
| API contract | `models.py`, `api/` routes | `frontend/src/types.ts`, API client, workflow output | route contract test + frontend build |
| UI/review workspace | `frontend/src/components/` | `frontend/src/api.ts`, `frontend/src/types.ts`, backend response contract | `pnpm run check`, `pnpm run build` |
| Case persistence and queue queries | `services/cases.py`, `services/postgres_cases.py`, `services/case_store_factory.py`, `persistence/`, `alembic/`, `api/cases.py` | `models.py`, `config.py`, `main.py`, health API, `docs/persistence.md`, `tests/test_case_persistence.py`, `tests/test_api_contracts.py` | JSON/PostgreSQL page-parity tests, API-contract test, and migration review |
| Authentication / RBAC / audit | `services/authorization.py`, `services/audit.py`, `api/dependencies.py`, `api/audit.py` | `config.py`, `main.py`, mutation routes, `frontend/src/auth.ts`, `docs/authentication-and-audit.md`, `tests/test_authorization_audit.py` | token-validation and route-authorization tests; frontend type/build checks |
| Deployment/configuration | `config.py`, `.env.example`, `compose.yaml`, `backend/Dockerfile`, `backend/docker-entrypoint.sh`, `infra/`, `kubernetes/` | README, deployment, Kubernetes and multi-cloud docs, CI | container/config smoke tests, rendered Kubernetes guardrails, plus Terraform validation |

## Stable seams

- The frontend only talks to FastAPI through `/api`; it does not access providers
  or runtime files directly.
- The workflow owns triage sequencing. Services should not call workflow nodes.
- Retrieval accepts a deterministic triage result and returns advisory guidance.
- The telemetry adapter maps external payloads into `ScenarioRecord`; it does not
  decide a failure family.
- The case store owns persistence; callers should not write `cases.json` directly.

## High-risk changes

Read the full workflow and contracts before changing any of the following:

- case/triage field names;
- the failure-family taxonomy;
- human-review or rule-approval checks;
- RAG approval/corpus-version filters;
- persistence format or checkpoint IDs.
- authentication mode, token claims, role permissions, or audit-event fields.

These changes cross API, frontend, provenance, evaluation, and workflow state.
