# Azure AKS deployment overlay

This overlay runs the Kubernetes application on an **existing AKS cluster**; it
does not create AKS, networking, ACR, Entra identities or add-ons. It preserves
the Azure Container Apps reference as a separate deployment choice. The overlay
and its secret example require live-account validation before they can be
described as deployed or production-ready.

## Architecture and prerequisites

- An AKS cluster with Linux nodes, Azure Disk CSI, a network policy implementation
  that enforces Kubernetes NetworkPolicy, and permission to pull private ACR
  images. Configure cluster-to-registry access separately.
- The `triagent-azure-disk` StorageClass uses Standard SSD LRS, `WaitForFirstConsumer`
  and `Retain`. Retained disks can continue to incur charges after PVC deletion;
  inventory them and follow the approved retention/cleanup process. Review disk
  encryption, key management, backup, region and availability-zone requirements.
- One backend replica with `Recreate`, `ReadWriteOnce` storage and no backend
  HPA. RWO is node-scoped, not fencing; it does not guarantee a single writer
  during all failures. Provide operational fencing and recovery before any
  sensitive use or scaling.
- The NetworkPolicy permits backend ingress from the frontend Pod selector only
  **when the selected AKS network policy implementation enforces it**. It is not
  a complete egress, namespace-isolation or tenant-security policy.
- The base configuration has `AUTH_MODE=disabled`, no TLS ingress and is for an
  isolated synthetic-data demo. Services are ClusterIP; do not make it public.
  Configure OIDC, a public SPA build, TLS and customer security controls before a
  public or sensitive deployment.

## Deploy the no-key reference

1. Review the subscription, cluster, region, permissions, storage retention and
   cost budget. Confirm Azure Disk CSI and ACR access. Publish the backend/frontend
   images; build the frontend with `VITE_API_URL=` for the same-origin proxy.
2. Replace both `example.invalid` images in
   `kubernetes/overlays/azure/kustomization.yaml` with approved ACR image references
   pinned by digest in your deployment configuration. The placeholders fail closed
   rather than pulling an unintended image. Do not commit credentials.
3. Configure `kubectl` for the intended AKS cluster and confirm the subscription
   and context. Render and review `kubectl kustomize kubernetes/overlays/azure`;
   apply only after the infrastructure and permissions have been approved.
4. Seed the 30 locally generated MetaDrive cases into the fresh volume using the
   [local seeding procedure](kubernetes.md#3-seed-the-corpus-into-an-empty-volume).
   Port-forward the frontend and verify case review, logs, restart recovery and
   role configuration before any broader use.

Plan disk attachment, node and zone failures, backup/restore, data residency and
cost controls separately. The overlay does not provision managed PostgreSQL,
Qdrant or a public gateway.

## Optional Key Vault example

`kubernetes/overlays/azure-secrets` extends the baseline with an Entra Workload
Identity service account, Pod label and Azure `SecretProviderClass` for one model
API key. The client ID, tenant ID and vault name are **placeholders** that must be
replaced with the intended environment's values. Never put the secret value in the
repository.

Enable AKS OIDC/workload identity and the Key Vault Secrets Store CSI provider,
including Kubernetes Secret sync. Create the federated credential and grant a
least-privilege Key Vault role to the workload identity. This example syncs a
Kubernetes Secret and then sets `LLM_API_KEY` from `secretKeyRef`; the key is
therefore also present in the Kubernetes API and container environment. Apply
cluster RBAC, encryption, restricted diagnostics and retention policies accordingly.

The model remains disabled by default even if the secret exists. To use Azure
OpenAI, configure the non-secret provider settings in a separately reviewed
deployment overlay and verify the backend's [provider contract](model-providers.md).
Secret rotation and environment-variable refresh must be tested; a restarted Pod
may be required. The AKS workload identity, CSI secret sync, ACR access and
end-to-end model request are **not verified by local Kustomize rendering**.

See [AKS Workload Identity with Key Vault CSI](https://learn.microsoft.com/en-us/azure/aks/csi-secrets-store-identity-access)
and the [Kubernetes storage access-mode documentation](https://kubernetes.io/docs/concepts/storage/persistent-volumes/).
