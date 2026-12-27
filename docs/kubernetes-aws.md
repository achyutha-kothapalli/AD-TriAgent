# Amazon EKS deployment overlay

This overlay runs the Kubernetes application on an **existing EKS cluster**; it
does not create EKS, VPCs, node groups, ECR repositories, IAM roles or add-ons.
It preserves the ECS/Fargate reference as a separate deployment choice. The
overlay and its secret example require live-account validation before they can be
described as deployed or production-ready.

## Architecture and prerequisites

- An EKS cluster with EC2 worker nodes, an installed/configured Amazon EBS CSI
  driver, a network plugin that enforces Kubernetes NetworkPolicy, and access to
  the private ECR images. This reference does not target EKS Fargate: dynamic EBS
  volumes and the AWS secrets CSI provider have node/add-on requirements.
- The `triagent-ebs-gp3` StorageClass provisions encrypted gp3 volumes, uses
  `WaitForFirstConsumer`, and retains the underlying volume after PVC deletion.
  Retained EBS volumes can continue to incur charges and must be inventoried.
- One backend replica with `Recreate`, `ReadWriteOnce` storage and no backend
  HPA. RWO is node-scoped, not fencing; it does not guarantee a single writer
  during all failures. Provide operational fencing and recovery before any
  sensitive use or scaling.
- The NetworkPolicy permits backend ingress from the frontend Pod selector only
  **when the cluster network plugin enforces it**. It is not a complete egress,
  namespace-isolation or tenant-security policy.
- The base configuration has `AUTH_MODE=disabled`, no TLS ingress and is for an
  isolated synthetic-data demo. Services are ClusterIP; do not make it public.
  Configure OIDC, a public SPA build, TLS and customer security controls before a
  public or sensitive deployment.

## Deploy the no-key reference

1. Review the cluster, account, region, permissions, storage retention and cost
   budget. Install the EBS CSI driver with its scoped AWS permissions. Create and
   review your own ECR repositories and publish the backend/frontend images; the
   frontend must be built with `VITE_API_URL=` for the same-origin proxy.
2. Replace both `example.invalid` images in
   `kubernetes/overlays/aws/kustomization.yaml` with approved ECR image references
   pinned by digest in your deployment configuration. The placeholders fail
   closed rather than pulling an unintended image. Do not commit credentials.
3. Configure `kubectl` for the intended cluster with the AWS CLI and confirm its
   context. Render and review `kubectl kustomize kubernetes/overlays/aws`; then
   apply only after the infrastructure and permissions have been approved.
4. Seed the 30 locally generated MetaDrive cases into the fresh volume using the
   [local seeding procedure](kubernetes.md#3-seed-the-corpus-into-an-empty-volume).
   Port-forward the frontend and verify case review, logs, restart recovery and
   role configuration before any broader use.

The EBS volume is tied to an availability zone. Plan backup/restore, node and AZ
failure, encryption key policy, data residency and cost controls separately.
The overlay does not provision managed PostgreSQL, Qdrant or a public gateway.

## Optional Secrets Manager example

`kubernetes/overlays/aws-secrets` extends the baseline with an IRSA-annotated
service account and an AWS `SecretProviderClass` for one model API key. Both the
role ARN and secret ARN are **invalid placeholders** that must be replaced with
values for the intended account. Never put the secret value in the repository.

Install and configure the Secrets Store CSI driver and AWS Secrets and
Configuration Provider on compatible nodes, including the driver's Kubernetes
Secret sync capability. Configure the EKS OIDC provider and a least-privilege IAM
role restricted to the service account and secret; grant scoped KMS decrypt if a
customer-managed key requires it. This example syncs a Kubernetes Secret and then
sets `LLM_API_KEY` from `secretKeyRef`; the key is therefore also present in the
Kubernetes API and container environment. Apply cluster RBAC, encryption,
restricted diagnostics and retention policies accordingly.

The model remains disabled by default even if the secret exists. To use it,
configure the non-secret provider settings in a separately reviewed deployment
overlay and verify the backend's [provider contract](model-providers.md). Secret
rotation and environment-variable refresh must be tested; a restarted Pod may be
required. The AWS cloud provider, CSI identity, secret sync and end-to-end LLM
request are **not verified by local Kustomize rendering**.

See [AWS EKS Secrets Manager guidance](https://docs.aws.amazon.com/eks/latest/userguide/manage-secrets.html)
and the [Kubernetes storage access-mode documentation](https://kubernetes.io/docs/concepts/storage/persistent-volumes/).
