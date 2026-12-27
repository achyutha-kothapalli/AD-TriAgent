# Kubernetes PostgreSQL release operations

The optional `aws-postgres` and `azure-postgres` overlays select PostgreSQL for
the case store and LangGraph checkpoints. They target existing EKS or AKS
clusters and externally managed PostgreSQL; they do not create or secure a
database. The application still needs its persistent volume for the scenario
corpus, graph and other file-backed state. Keep **one backend replica** and the
`Recreate` strategy; PostgreSQL alone does not make the entire workflow safe for
multiple writers.

These are deployment examples, not evidence that migrations, recovery, cloud
identity or the application have been tested against a live managed database.
Read [persistence](persistence.md) and the existing [operations runbook](operations-runbook.md)
before designing a release for a real environment.

## Secret and identity boundaries

Provision the following Kubernetes Secrets in the `triagent` namespace through
your organization's approved secret delivery process, with TLS-protected database
connections, appropriate network access, encryption at rest and narrow Kubernetes
RBAC. Do not commit credentials, place them in manifests or paste them in logs.

| Secret name | Required key | Intended privileges |
| --- | --- | --- |
| `triagent-runtime-databases` | `DATABASE_URL` | Case-store runtime account, without schema ownership |
| `triagent-runtime-databases` | `CHECKPOINT_DATABASE_URL` | Checkpoint runtime account with required data access |
| `triagent-case-migration` | `DATABASE_URL` | Separate account authorized to migrate case/audit schema |
| `triagent-checkpoint-migration` | `CHECKPOINT_DATABASE_URL` | Separate account authorized to set up checkpoint schema |

The case URL must use `postgresql+psycopg://`; the checkpoint URL supports
`postgresql://` or `postgresql+psycopg://`. Follow the database provider's TLS
settings. Schema and runtime identities may point to different databases or
schemas as appropriate, but each migration must target the **same database and
schema** as its corresponding runtime connection. Confirm all required grants,
including access to tables created by the migration identity, before rollout.

The optional AWS/Azure CSI examples synchronize an **LLM key only**, not these
database Secrets. Integrate database secret synchronization separately, or
provision the Secrets through an approved operator process. Kubernetes Secrets
and environment variables still require access controls; rotations must be
tested and environment-based changes require a Pod restart to take effect.

## Controlled migration and release

1. Choose a maintenance/release window, stop competing migrations and writers,
   check schema compatibility, and verify database and volume backups and a
   restore procedure. Arrange network and DNS access for both Jobs and backend.
2. Select the same reviewed backend image digest for migration and runtime.
   The job templates intentionally contain `example.invalid` and cannot run
   until replaced in an operator-controlled copy. Confirm the namespace and
   the migration Secrets before creating the Jobs.
3. Run case migration and checkpoint setup once each as separate release
   operations. For example, from the repository root in PowerShell, with an
   actual approved digest substituted for the placeholder:

   ```powershell
   $image = 'YOUR_REGISTRY/triagent-backend@sha256:REPLACE_WITH_APPROVED_DIGEST'
   kubectl set image --local -f kubernetes/jobs/case-migration.yaml "migrate=$image" -o yaml | kubectl create -f -
   kubectl set image --local -f kubernetes/jobs/checkpoint-setup.yaml "setup=$image" -o yaml | kubectl create -f -
   kubectl -n triagent get jobs
   ```

   Record the generated names. Inspect each Job's status and sanitized logs;
   investigate a failure before running another. `backoffLimit: 0` prevents
   an automatic retry, but does not stop two operators from starting the same
   Job. Use a release lock and avoid concurrent executions. Jobs are not part
   of the application overlays and do not run automatically during startup.
4. Configure the matching image digests in an operator-owned Kustomize overlay,
   provision the runtime Secret and apply `aws-postgres` or `azure-postgres`.
   Seed the MetaDrive corpus on the PVC as described in the cloud/local guides.
   Validate readiness, an authorized synthetic review and recovery. The base
   configuration disables authentication; enable and validate the existing OIDC
   configuration before any real users or sensitive data are allowed access.
5. Monitor failures and database health. Back up PostgreSQL and persistent
   volume data as separate concerns and test a coordinated restore. Rolling
   back an image does not undo a schema migration; use the approved compatibility
   and restore plan rather than an automatic downgrade.

CI renders overlays and validates native Kubernetes resources against a local
API server. It does not connect to PostgreSQL, exercise provider CSI drivers, or
verify either migration Job against a live database.
