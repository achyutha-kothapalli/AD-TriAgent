# Deployment guide

## Local production-shaped demo

Generate the 30-case corpus once, then start the complete stack:

```powershell
cd backend
uv run python -m app.scenarios.generate --count 30 --output ../data/generated
cd ..
docker compose up --build
```

Open `http://localhost:5173`; dependency-free liveness is at
`http://localhost:8000/live`, informational health is at `http://localhost:8000/health`, and
core readiness is at `http://localhost:8000/ready`. Docker mounts generated scenarios read-only and
keeps case state, the SQLite LangGraph checkpoint database, telemetry, and the
quality-gated customer-scenario overlay in the named `triage-runtime` volume.

`/ready` verifies the scenario repository, case repository, and guidance catalog.
It returns `200 degraded` when the approved local RAG fallback is serving; that is
still safe to route because deterministic evidence and human review remain
available. It intentionally does not probe optional LLM or Slack providers, which
would add cost, leak operational timing, and make a non-decision dependency block
triage.

## Container runtime boundary

The Compose backend uses an immutable application filesystem, a `noexec` temporary
filesystem, and a named volume mounted only at `data/runtime`. Its entrypoint
starts as root solely to initialise the Docker-created runtime-volume ownership;
the FastAPI process then runs as the unprivileged `triagent` user. Generated
scenarios remain mounted read-only.

For cloud-mounted filesystems, the workload contract disables the entrypoint's
recursive ownership change. Cloud operators must provision and test write access
for the unprivileged application identity. See the [infrastructure guide](../infra/README.md)
for the Azure Files and EFS boundary; local container tests do not prove cloud mount behavior.

The backend image deliberately has no credentials baked into it. Set server-only
LLM, Qdrant, Slack, database, and MLflow settings through the deployment secret
manager or a local `.env` file. `compose.yaml` explicitly forwards every backend
provider, graph, retrieval, and observability setting documented in `.env.example`;
frontend `VITE_*` values remain public build-time configuration only.

This improves the local production-shaped demo but is not a substitute for network
policy, image scanning, secret rotation, backups, or a managed identity boundary
in a customer deployment.

## Optional vector retrieval

The default image starts with the dependency-free TF-IDF retrieval backend. To
enable the bundled Qdrant service, set `RAG_BACKEND=qdrant` and start Compose with
the `vector` profile:

```powershell
docker compose --profile vector up --build
```

The `qdrant-storage` volume retains the vector collection. For a managed Qdrant
deployment, omit the local service and set `QDRANT_URL` plus `QDRANT_API_KEY` in
the deployment secret manager. The vector corpus must remain allow-listed and
versioned; do not allow a runtime user to ingest arbitrary documents.

## Optional MLflow tracing

Set `MLFLOW_ENABLED=true` to write redacted workflow traces to the local SQLite
database `data/runtime/mlflow.db`. After processing at least one scenario, view
the local trace UI with:

```powershell
cd backend
uv run mlflow ui --backend-store-uri "sqlite:///../data/runtime/mlflow.db" --port 5000
```

Open `http://localhost:5000`. For a hosted MLflow deployment, configure
`MLFLOW_TRACKING_URI` through the deployment secret manager instead. The project
does not deploy an MLflow server itself. Keep `MLFLOW_LANGCHAIN_AUTOLOG=false`
for real or unreviewed data: the default manual spans contain safe metadata only,
whereas LangChain/LangGraph auto-tracing can capture prompts and responses.

## Hosted demo hand-off

Deploy the backend and frontend as separate services, set the frontend build-time
`VITE_API_URL` to the public backend URL, then set `CORS_ORIGINS` to the frontend
origin. Use a persistent volume for `data/runtime` and supply secrets only through
the hosting provider's secret manager. Keep `LLM_ENABLED=false` for a no-key demo.

The public demo must use only the supplied synthetic corpus. Although the backend
can accept profile-controlled telemetry into its runtime overlay, do not upload
real vehicle telemetry or credentials to a shared demonstration deployment.

## Identity and audit for a hosted deployment

Do not make the local `AUTH_MODE=disabled` demo public. Configure an OIDC issuer,
API audience, JWKS URL, and role claim for the backend, then rebuild the frontend
with the public PKCE client configuration. No OIDC client secret belongs in the
frontend image or `.env` file. The [authentication and audit guide](authentication-and-audit.md)
contains the role matrix, audit schema, and provider setup checklist.

## Persistence boundary

The default `AsyncSqliteSaver` provides durable checkpoints for a single demo
instance. An optional PostgreSQL saver requires a separately run schema setup;
see the persistence guide. Neither option by itself enables multiple workers.

The default JSON case store is equally intended for the local synthetic demo. An
operator can select `CASE_STORE_BACKEND=postgresql` to store case documents in
PostgreSQL JSONB, after running the committed Alembic migration. This improves
durability and enables indexed operational queries, but does not make the current
workflow multi-replica because the checkpointer and optional embedded graph retain
their single-writer limits. Follow the [PostgreSQL persistence guide](persistence.md)
for secret handling, migration ownership, and local Compose setup.

When `GRAPH_BACKEND=relate`, the RelateDB directory at `RELATE_GRAPH_PATH` is also
single-process/single-writer. Keep it on the persistent runtime volume and run one
FastAPI worker only. Do not mount that path into multiple writable replicas. See
[the RelateDB graph guide](relate-graph.md) for the verified migration procedure
and operational limits.

## AWS or Azure reference deployments

The repository provides separate Terraform roots for AWS and Azure. Select one
provider per environment; this is multi-cloud portability rather than a
cross-cloud, active-active system. The current JSON case store and SQLite
LangGraph checkpoint store require one backend replica regardless of provider.

See [the multi-cloud deployment choice](multi-cloud-deployment.md) and the
[infrastructure operator guide](../infra/README.md) for provider services,
remote-state setup, image bootstrap, corpus seeding, and validation commands.
