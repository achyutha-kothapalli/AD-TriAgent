# Multi-cloud deployment choice

AD-TriAgent can be deployed completely on either AWS or Azure through separate
Terraform roots. This is a portability design: one environment runs in one
cloud. It is not an active-active or cross-cloud failover architecture.

| Application capability | AWS reference | Azure reference |
| --- | --- | --- |
| Backend and frontend containers | ECS Fargate behind ALB | Azure Container Apps |
| Container registry | ECR | Azure Container Registry |
| Persistent POC runtime data | EFS | Azure Files |
| Synthetic-corpus archive | S3 | Storage Account (available for Blob integration) |
| Logs and runtime telemetry | CloudWatch Logs | Log Analytics / Azure Monitor |
| Managed identity for registry pull | ECS task execution role | User-assigned managed identity with `AcrPull` |
| Vector retrieval | External Qdrant or TF-IDF | External Qdrant or TF-IDF |

The implementation is at [infra/README.md](../infra/README.md). Each provider
has its own state backend configuration, lockfile, root module, and service
modules, so a user selects a cloud by running Terraform in that provider root.

## Guardrails

- The current app uses JSON case persistence and SQLite LangGraph checkpoints,
  so the Terraform contract enforces one backend replica.
- `GRAPH_BACKEND=relate` is an embedded single-writer graph store and also
  requires one backend replica.
- No API, LLM, Qdrant, Slack, or MLflow secret is written to Terraform variables
  or source control.
- Generated scenarios are seeded by an explicit one-off cloud task/job before a
  user opens the review workspace.

PostgreSQL-backed application persistence, authentication/RBAC, and managed
secret references are intentionally separate roadmap branches. They are the
prerequisites for a production multi-replica deployment.
