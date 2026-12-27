# Kubernetes deployment reference

AD-TriAgent can be run on Kubernetes as an optional deployment path alongside
the existing Docker Compose, AWS ECS and Azure Container Apps references. This
baseline is a **single-backend, synthetic-data POC**, not a production or
multi-tenant deployment. See [local setup](../docs/kubernetes.md).

```text
kubernetes/
  base/             application Deployments, Services, config, volume and proxy
  overlays/local/   local kind/Kustomize configuration
  overlays/aws/     EKS application overlay and encrypted EBS StorageClass
  overlays/aws-secrets/  optional EKS CSI / Secrets Manager example
  overlays/aws-postgres/ optional EKS PostgreSQL settings
  overlays/azure/   AKS application overlay and Azure Disk StorageClass
  overlays/azure-secrets/  optional AKS CSI / Key Vault example
  overlays/azure-postgres/ optional AKS PostgreSQL settings
  components/postgres/ shared PostgreSQL configuration and Secret references
  jobs/             manually started schema migration and checkpoint setup
```

The frontend Nginx container serves the UI and proxies `/api/` to the backend,
so build the UI with an empty `VITE_API_URL`. Services are `ClusterIP`; the local
walkthrough uses port forwarding and deliberately creates no public ingress.
`AUTH_MODE=disabled` and no LLM key are for the isolated synthetic demo only.

The backend runs as UID/GID 10001, uses a read-only root filesystem, a writable
temporary directory and one persistent volume. The current Nginx frontend image
still runs its default image configuration and is not covered by the backend's
non-root claim. The readiness check requires a complete indexed scenario corpus
and core `/ready` checks; `/live` tests only process responsiveness.

One backend replica and `Recreate` reduce overlapping writers. `ReadWriteOnce`
is a **node-level** volume access mode, not a fencing mechanism: it does not
guarantee one writer under all failures. Do not add a backend HPA or multiple
replicas until every state store, concurrent workflow and recovery path has a
verified design. Use approved storage, fencing and ownership procedures in a
real environment.

GitHub CI validates rendered Kustomize resources and attempts a kind smoke test
including a backend restart. The CI smoke fixture is intentionally a small,
explicitly labelled test fixture; it is **not** a MetaDrive-generated corpus.
The real demo corpus must be generated locally with MetaDrive and seeded as
documented. A CI pass does not establish AWS/AKS deployment or production safety.

For AWS prerequisites, IAM, secrets and deployment steps, see the
[EKS overlay guide](../docs/kubernetes-aws.md). It targets an existing cluster;
it does not provision one.

For Azure prerequisites, workload identity, Key Vault and deployment steps, see
the [AKS overlay guide](../docs/kubernetes-azure.md). It likewise targets an
existing cluster and does not create one.

For optional PostgreSQL settings, separate migration identities, manual Jobs and
release precautions, see the [Kubernetes operations guide](../docs/kubernetes-operations.md).
