# AD-TriAgent agent handoff guide

## Mission and non-negotiable boundaries

AD-TriAgent is an evidence-first, **human-governed** disengagement review POC.
It is not a vehicle-control system.

- Deterministic telemetry evidence selects the preliminary failure family.
- Retrieval suggests investigation directions only; it cannot change routing,
  establish root cause, declare compliance, or activate a rule.
- LLM output may explain supplied evidence and approved RAG passages only.
- A system owner may activate a rule only after a passing regression test.
- Keep credentials server-side. Do not expose LLM, Qdrant, Slack, or MLflow secrets
  to the React client.

Read [README.md](README.md), [architecture](docs/architecture.md), and the
relevant module documentation before changing behavior.

## Repository map

| Area | Owns | Start here |
| --- | --- | --- |
| HTTP API and composition | FastAPI startup, dependency wiring, routes | `backend/app/main.py` |
| Domain contracts | API payloads and scenario records | `backend/app/models.py` |
| Workflow | LangGraph node order and human-review gate | `backend/app/workflows/triage.py` |
| Deterministic triage | Metric extraction and failure-family routing | `backend/app/services/evidence.py` |
| Retrieval | Approved RAG documents, chunking, lexical/Qdrant retrieval | `backend/app/services/retrieval.py`, `docs/rag.md` |
| Case/rule provenance | JSON case store, selectable NetworkX/RelateDB graph, rule lifecycle | `backend/app/services/cases.py`, `backend/app/graph/contracts.py`, `backend/app/graph/factory.py`, `backend/app/graph/relate_store.py`, `backend/app/services/rules.py` |
| Customer ingestion | Canonical scenario mapping from external telemetry | `backend/app/integrations/telemetry_adapter.py`, `docs/data-contract.md` |
| Simulation | MetaDrive corpus generation and replay files | `backend/app/scenarios/` |
| Frontend | React review workspace and API shapes | `frontend/src/` |
| Cloud infrastructure | AWS/Azure reference roots and shared workload guardrails | `infra/README.md`, `infra/modules/workload-contract/`, `infra/aws/`, `infra/azure/` |

See [module ownership and change impact](docs/module-map.md) for required tests
and dependent surfaces.

## Local development

Use the no-key default for normal work:

```dotenv
LLM_ENABLED=false
RAG_BACKEND=tfidf
MLFLOW_ENABLED=false
```

### Python version on Windows

Use **CPython 3.12** for local Windows reproduction. The MetaDrive dependency
pulls `pygame==2.6.1`; its locked Windows wheels support Python 3.11–3.13, but
not Python 3.14. If uv selects Python 3.14, it falls back to a fragile pygame
source build and can fail with `No module named 'distutils.msvccompiler'`.
The repository root contains `.python-version` with this preference for uv.

From `backend`, install and select the supported interpreter explicitly:

```powershell
uv python install 3.12
$env:UV_LINK_MODE = "copy"
uv sync --extra dev --python 3.12 --link-mode copy
```

Use `uv run --python 3.12 ...` for setup, tests, generation, and the backend
server. Do not solve this error by adding private pygame build dependencies or by
installing compiler toolchains; selecting Python 3.12 uses the published wheel.

Copy `.env.example` to `.env` if needed. Never commit `.env`, `data/runtime`, or
generated scenarios. Generated MetaDrive scenarios live in `data/generated/` and
are intentionally ignored by Git.

Backend commands:

```powershell
cd backend
uv sync --extra dev --python 3.12 --link-mode copy
uv run --python 3.12 pytest
uv run --python 3.12 ruff check .
```

Frontend commands:

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm run check
pnpm run build
```

The MetaDrive/Panda3D dependency may be restricted by Windows Application Control.
Do not remove MetaDrive merely to make a local test pass. Run focused tests that do
not need scenario generation when this environment limitation occurs, record the
limitation, and keep `.github/workflows/ci.yml` responsible for a clean Linux
full-suite run.

## Change rules

1. Keep scope narrow. Do not mix unrelated refactors with a feature change.
2. Update the relevant contract, tests, and documentation in the same change.
3. For an API response change, inspect `backend/app/models.py`, routes, workflow
   output, `frontend/src/types.ts`, and the affected React component.
4. For a cloud-infrastructure change, preserve separate provider state, no secrets
   in Terraform, single-writer guardrails, provider validation, and operator docs.
5. For a graph backend change, preserve the repository contract, parameterized
   Cypher boundary, backend parity tests, and single-writer deployment limit.
6. For a RAG change, preserve document approval metadata, corpus versioning,
   failure-family filtering, passage citations, and the advisory decision boundary.
7. For workflow changes, preserve the explicit `awaiting_human_review` state and
   trace/observer coverage.
8. Use Pydantic models for new external/API contracts; avoid adding new broad
   `dict[str, Any]` payloads.
9. Do not make an automatic rule activation or an LLM safety decision.

## Completion checklist

- Focused tests pass; run the full suite when the environment allows it.
- `ruff check` and frontend type/build checks pass.
- `git diff --check` passes.
- Documentation describes any new configuration, safety boundary, or operator step.
- The commit states one meaningful outcome and does not include secrets or generated
  runtime files.
