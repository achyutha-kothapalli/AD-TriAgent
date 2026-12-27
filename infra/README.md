# Multi-cloud deployment reference

This directory is a **multi-cloud deployable reference**, not an active-active
multi-cloud topology. Choose exactly one provider per environment and manage its
state independently:

| Choice | Root module | Workload services |
| --- | --- | --- |
| AWS | `infra/aws/environments/dev` | ECS Fargate, ALB, ECR, EFS, S3, CloudWatch |
| Azure | `infra/azure/environments/dev` | Container Apps, ACR, Azure Files, Blob-capable Storage Account, Azure Monitor/Log Analytics |

The shared `modules/workload-contract` module provides only the application
contract and guardrails. Provider roots compose their own native networking,
identity, runtime storage, and observability resources; there is no fragile
`cloud = "aws" | "azure"` switch in a single Terraform state.

## Current application boundary

The POC defaults to local LangGraph checkpoints and embedded provenance storage.
Both stacks enforce **one backend replica**. Optional PostgreSQL case storage or
checkpoints do not remove the embedded graph and other single-writer limits.

Use `RAG_BACKEND=tfidf` by default. A managed Qdrant endpoint may be supplied,
but this infrastructure intentionally does not operate a Qdrant cluster. Never
place application credential values in `.tfvars`, source, or CI logs. Reference
secrets in the cloud secret manager as described below, and protect Terraform
state: the Azure Files account access key can be present in state.

Cloud mounts set `TRIAGE_MANAGE_RUNTIME_OWNERSHIP=false`: the entrypoint does not
attempt recursive `chown` on Azure Files or an identity-mapped EFS access point.
Provision a writable mount for the workload, and verify that the unprivileged
container can create both `generated/` and `runtime/` before seeding. The EFS
access point maps file operations to its configured POSIX user; Azure Files mount
permissions must likewise allow the container user to write. Do not copy real
telemetry to a demo share. GitHub Actions checks a provisioned local Docker volume;
this is not evidence that either cloud filesystem has been tested.

## Prerequisites

- Terraform 1.16 or later.
- An AWS account and AWS CLI/OIDC credentials, **or** an Azure subscription and
  Azure CLI/OIDC credentials.
- Docker plus permission to push immutable images to the selected cloud registry.
- A remote-state bucket/container created under your organization's state and
  access-control policy.

## Validate without credentials or provisioning

```powershell
terraform fmt -check -recursive infra
terraform -chdir=infra/aws/environments/dev init -backend=false
terraform -chdir=infra/aws/environments/dev validate
terraform -chdir=infra/azure/environments/dev init -backend=false
terraform -chdir=infra/azure/environments/dev validate
```

The CI workflow performs these commands with `-backend=false`. It validates HCL
and provider schemas only; it cannot plan against an account or create resources.

## Deploy one provider

1. Copy the selected `terraform.tfvars.example` and `backend.hcl.example` to
   untracked local files.
2. Configure encrypted remote state and locking. AWS uses S3 state; Azure uses
   an Azure Storage backend. Do not share a state file across clouds.
3. Bootstrap the provider registry once, push digest-pinned application images,
   then run a full plan/apply. The first bootstrap may target only the registry
   module; do not use targeted applies as a normal deployment practice.
4. Run the provider's manual corpus-seeding workload once. It generates the 30
   synthetic scenarios on the provider's persistent runtime volume.
5. Configure OIDC before public access. The Terraform reference rejects
   `environment = "prod"` unless `auth_mode = "oidc"` and the issuer, audience,
   and JWKS endpoint are supplied. Build the React image separately with its
   public PKCE settings; never put a client secret in Terraform or the image.
6. Verify `/ready`, sign in with a least-privilege viewer and owner account, run
   a triage case, inspect `/api/audit`, and check provider logs. Keep the LLM
   disabled until an approved server-side secret and provider are configured.

The application images are separate from Terraform because image builds are an
artifact-promotion concern, not an infrastructure-plan side effect.
The optional manually dispatched image publishing workflow and its required
GitHub environment settings are described in [cloud image release](../docs/cloud-image-release.md).

## Server-side secret references

The optional Azure `key_vault_id` and `backend_secret_uris` settings reference an
existing RBAC-enabled Key Vault and secret URIs. The backend receives a separate
managed identity with `Key Vault Secrets User` scoped to that vault. Use a
dedicated vault or narrow the role assignment according to the operator's access
policy; this grants the identity access to secrets in that vault, not just the
referenced names. Create secret values outside Terraform. Container Apps resolves
the URI using the identity. Azure role propagation can delay the first revision.

AWS `backend_secret_arns` maps the same allowed environment names to existing
Secrets Manager ARNs. The ECS execution role receives `GetSecretValue` only for
those ARNs. For a customer-managed KMS key, grant a scoped `kms:Decrypt` permission
and update the key policy outside this reference. Restart/redeploy tasks after
rotation according to the provider's secret delivery semantics.

Allowed names: `LLM_API_KEY`, `QDRANT_API_KEY`, `DATABASE_URL`,
`CHECKPOINT_DATABASE_URL`, and
`SLACK_WEBHOOK_URL`. Secret references are metadata and may appear in state;
their values must not be provided to Terraform. Restrict permission to view
Container Apps or ECS environment information and avoid logging credentials.
These integration paths require a real provider smoke test; Terraform validation
does not prove identity access, secret rotation, or application startup.

## Optional cloud model configuration

The provider roots accept `llm_config`, containing non-secret provider, model and
endpoint settings. It defaults to disabled. To enable it, configure the selected
provider's required fields and reference `LLM_API_KEY` from the provider's secret
manager. The Terraform contract rejects an enabled model without its required
endpoint or without a key reference. This Azure example contains no credential:

```hcl
llm_config = {
  enabled           = true
  provider          = "azure_openai"
  model             = "your-model-name"
  base_url          = ""
  azure_endpoint    = "https://your-resource.openai.azure.com/"
  azure_deployment  = "your-deployment"
  azure_api_version = "your-supported-api-version"
}
```

Put no credentials in endpoints, Terraform variables, state or browser build
variables. Use the same non-secret object for AWS-hosted workloads connecting to
an approved compatible provider. An AWS Bedrock adapter is not implemented. A
configuration plan alone does not prove model access, content quality or costs.

## Provider-specific notes

### AWS

The AWS root puts frontend and backend behind one ALB. The listener sends
`/api/*`, `/health`, `/ready`, `/docs*`, and `/openapi.json` to FastAPI; all other traffic
goes to the React Nginx container. Build the frontend with an empty
`VITE_API_URL` so its relative API calls share that origin.

EFS mounts at `/app/data`, holding both generated scenario JSON and the POC's
runtime artifacts. S3 is a private, versioned corpus archive; the current app
does not read directly from S3, so explicitly copy or seed the corpus into EFS.

### Azure

Azure Container Apps exposes separate backend and frontend origins. Build the
frontend image with the backend Container App URL in `VITE_API_URL`, then set
the deployed frontend URL in `cors_origins` before the final apply. Azure Files
mounts at `/app/data`; start the generated Container Apps Job once to seed the
synthetic corpus.

The Azure Files storage account access key is referenced by Terraform's
environment storage resource and can be present in state. Protect the Azure
remote state as sensitive data, with restricted access, encryption, and locking.

## Out of scope by design

- Cross-cloud replication, failover, or shared state.
- Provisioning model resources and granting their deployment-specific permissions.
- Multi-replica backend operation before PostgreSQL persistence and a shared
  LangGraph checkpointer are introduced.
- Public production exposure without HTTPS/custom domains, identity, threat
  modelling, a cost budget, and an operator review.
