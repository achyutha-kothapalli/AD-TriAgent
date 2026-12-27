# PostgreSQL case persistence

## Scope and decision boundary

`CASE_STORE_BACKEND=postgresql` moves triage case documents from the local JSON
demo store to PostgreSQL. It does not change deterministic evidence routing,
LangGraph node order, human review, rule testing, or rule-activation authority.
The JSON document is stored in a `triage_cases.payload` JSONB column, with indexed
case ID, scenario ID, status, primary failure family, and lifecycle timestamps for
operational queries.

The default remains `CASE_STORE_BACKEND=json`, so a no-key synthetic demo needs no
database. The application selects one store at startup and never dual-writes. A
deliberate export/import tool is required before moving live data between stores.

## Local PostgreSQL setup

Use a least-privilege application account and keep the connection string in the
server-side `.env` file. Do not put it in the React environment or commit it.

```dotenv
CASE_STORE_BACKEND=postgresql
DATABASE_URL=postgresql+psycopg://triagent:replace-me@localhost:5432/triagent
```

Start only the database service. Compose requires an explicit password to avoid a
published default credential:

```powershell
$env:POSTGRES_PASSWORD = "use-a-local-secret-manager-or-strong-dev-password"
docker compose --profile postgres up -d postgres
```

After the database reports healthy, run the schema migration from `backend`:

```powershell
uv run --python 3.12 alembic -c alembic.ini upgrade head
uv run --python 3.12 uvicorn app.main:app --reload --port 8000
```

For the Compose backend, use a connection string whose host is `postgres`, run
the migration as a one-off backend container, and then start the stack:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://triagent:replace-me@postgres:5432/triagent"
$env:CASE_STORE_BACKEND = "postgresql"
docker compose --profile postgres run --rm backend uv run --no-sync alembic -c alembic.ini upgrade head
docker compose --profile postgres up --build
```

`DATABASE_URL` is validated to require the explicit `postgresql+psycopg://` driver
scheme. This prevents an accidental fallback to an unpinned or unavailable driver.

## Migration and rollout procedure

1. Back up the PostgreSQL database and record the intended Alembic revision.
2. Run `alembic ... upgrade head` once, as a release job with a migration-capable
   identity—not from every application replica.
3. Deploy the backend with `CASE_STORE_BACKEND=postgresql` and a least-privilege
   runtime identity that can read and write `triage_cases` but cannot alter schema.
4. Verify `/health` reports `"case_store": "postgresql"`, create a synthetic
   case, restart the backend, and confirm the case remains available.
5. Monitor connection failures, migration status, row growth, and backup/restore
   drills. Roll back application code before a destructive schema downgrade.

The first migration adds `triage_cases`; migration `20261217_01` adds the
identity-bound `triage_audit_events` table; migration `20261217_02` adds the
indexed primary-family envelope and keyset case-queue indexes. Downgrading any
retained operational table or index should be an operator-reviewed action.

## Operational case query

`GET /api/cases` requires `case:read` in OIDC mode and returns only a compact
`CaseSummary` page. It accepts bounded query parameters:

```text
GET /api/cases?status=awaiting_expert_review&primary_family=safety_conflict&limit=25
GET /api/cases?cursor=<next_cursor>&limit=25
```

The opaque cursor contains only the stable `(created_at, case_id)` ordering key;
it never embeds a case payload. Results are ordered newest-first and use keyset
pagination rather than SQL offsets. JSON and PostgreSQL case stores implement the
same filters and cursor contract. PostgreSQL uses envelope indexes for status and
primary-family queue queries; the full, version-tolerant review record remains in
the JSONB payload and is fetched through `GET /api/cases/{case_id}`.

## Current scaling boundary

PostgreSQL makes case persistence durable and queryable, but it does **not** make
the whole POC horizontally scalable. The default LangGraph checkpoint is SQLite;
the optional PostgreSQL checkpointer described below does not change the embedded
graph and other local state. Keep one backend replica until all shared-state and
concurrency constraints have been addressed and tested.

## Optional PostgreSQL checkpoints

`CHECKPOINT_BACKEND=postgresql` uses LangGraph's async PostgreSQL saver with a
bounded connection pool. Set a server-only `CHECKPOINT_DATABASE_URL` with a
`postgresql://` or `postgresql+psycopg://` scheme; this can point to a dedicated
checkpoint database. Use TLS and least-privilege access according to the provider.
The checkpoint contains workflow state, so apply retention, encryption, access,
backup and data classification policies. It is not a redacted telemetry store.

Run the LangGraph checkpoint schema setup **once as an operator-owned release
step** with schema privileges before deploying application replicas:

```powershell
cd backend
$env:CHECKPOINT_BACKEND = "postgresql"
$env:CHECKPOINT_DATABASE_URL = "postgresql://user:password@localhost:5432/triagent"
uv run --python 3.12 python -m app.checkpoint_setup
```

The runtime does not run PostgreSQL schema migrations at startup. Configure a
separate runtime identity with only the permissions needed by the created
checkpoint tables. Verify schema-version changes on dependency upgrades before
running the setup command again. Switching from SQLite does not migrate existing
checkpoints: define an explicit export, retention and rollback process before
using this for retained cases.

For AWS/Azure Terraform, set `checkpoint_backend = "postgresql"` and provide a
`CHECKPOINT_DATABASE_URL` secret reference using the selected provider's secret
manager. The Terraform guard rejects a PostgreSQL checkpoint selection without
that reference. Run the setup operation using an appropriately authorized release
job or workstation; do not inject the schema owner's credentials into the running
application. The CI PostgreSQL service tests checkpoint recovery across reopened
connections, but does not establish cloud network, security or multi-writer readiness.
