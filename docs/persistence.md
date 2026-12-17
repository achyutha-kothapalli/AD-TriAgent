# PostgreSQL case persistence

## Scope and decision boundary

`CASE_STORE_BACKEND=postgresql` moves triage case documents from the local JSON
demo store to PostgreSQL. It does not change deterministic evidence routing,
LangGraph node order, human review, rule testing, or rule-activation authority.
The JSON document is stored in a `triage_cases.payload` JSONB column, with indexed
case ID, scenario ID, status, and lifecycle timestamps for operational queries.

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
identity-bound `triage_audit_events` table. Downgrading either removes retained
operational evidence. Do not run a downgrade on a database containing cases or
audit events to retain.

## Current scaling boundary

PostgreSQL makes case persistence durable and queryable, but it does **not** make
the whole POC horizontally scalable. The LangGraph checkpoint remains SQLite and
the optional RelateDB graph remains single-writer. Keep one backend replica until
those components move to compatible shared stores and concurrency/load tests pass.
