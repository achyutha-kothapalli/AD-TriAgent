# Local Kubernetes: operator guide

This walkthrough runs an isolated synthetic-data demo with one backend replica.
It requires Docker, `kind`, `kubectl`, a compatible default Kubernetes storage
class, the repository's backend/frontend toolchains and a generated MetaDrive
corpus. The Kubernetes deployment is an additional option; it does not replace
Compose or the AWS/Azure reference stacks.

## 1. Prepare the real synthetic corpus

From the selected repository root, follow the README's Python 3.12 setup and run:

```powershell
cd backend
uv run --python 3.12 python -m app.scenarios.generate --count 30 --output ../data/generated
cd ..
```

Verify `data/generated/index.json` and the 30 `scenario-*.json` files exist.
The Kubernetes image intentionally does not download assets or generate scenarios
at startup. Generated data remains local and excluded from Git.

## 2. Create a local cluster and load images

Run the following from the repository root in PowerShell. `kind` uses Docker and
the named cluster will consume local machine resources. The frontend build must
use an empty `VITE_API_URL` so its `/api` requests use the bundled Nginx proxy.

```powershell
kind create cluster --name triagent --image kindest/node:v1.31.0
docker build -f backend/Dockerfile -t triagent-backend:local .
docker build -f frontend/Dockerfile --build-arg VITE_API_URL= -t triagent-frontend:local .
kind load docker-image triagent-backend:local triagent-frontend:local --name triagent
kubectl apply -k kubernetes/overlays/local
kubectl -n triagent get pods,pvc,services
```

The backend container can run but remains **NotReady** until its indexed corpus
is present. Verify the backend Pod is `Running` before seeding. A PVC stuck in
`Pending` usually indicates a missing or unsuitable default storage class.

## 3. Seed the corpus into an empty volume

Do this once for a fresh demo volume, before anyone uses the app. Copying a new
corpus over an existing store can invalidate case/provenance assumptions; back up
and use an explicit migration process before replacing retained data. The
readiness check waits for every scenario ID in the index, then checks `/ready`.

```powershell
$pod = kubectl -n triagent get pods -l app.kubernetes.io/name=triagent-backend -o jsonpath='{.items[0].metadata.name}'
kubectl -n triagent exec $pod -c backend -- mkdir -p /app/data/generated
kubectl -n triagent cp data/generated/. "${pod}:/app/data/generated" -c backend
kubectl -n triagent rollout status deployment/triagent-backend --timeout=180s
kubectl -n triagent rollout status deployment/triagent-frontend --timeout=180s
```

`kubectl cp` requires `tar` in the container and a compatible local tar utility.
If the volume does not allow UID/GID 10001 to write, fix the storage provisioning
and ownership according to the cluster's storage policy; do not make a retained
data directory world-writable as a workaround.

## 4. Open and verify the demo

```powershell
kubectl -n triagent port-forward service/triagent-frontend 5173:80
```

Open `http://localhost:5173`, run one case and inspect its pending human review.
In another terminal, inspect `kubectl -n triagent logs deployment/triagent-backend`
and `kubectl -n triagent get pods,pvc`. A backend restart should preserve the
case on the same volume; test only with disposable synthetic data.

`/live` is a dependency-free liveness endpoint. Kubernetes readiness additionally
checks the complete corpus index and the application's `/ready`; a `degraded`
retrieval fallback can still return HTTP 200. This is not a production safety
decision. The API's `/health` counts scenarios and should not be used as an
unconditional liveness check when storage is unavailable.

## Safety and operational limits

- Services are internal `ClusterIP`; do not add public ingress while auth is
  disabled. The demo has no TLS, tenant isolation or production security review.
- The backend uses one replica and `Recreate`; RWO is not a distributed lock.
  Storage fencing and split-brain handling need an explicit design.
- A local kind volume survives Pod replacement but may not survive deletion of
  the cluster or underlying storage. Do not delete the namespace, PVC or cluster
  until you understand which data will be removed and have any needed backup.
- A CI-only one-case fixture validates plumbing, not MetaDrive, performance or
  real-world safety. The user-facing corpus remains the MetaDrive-generated set.
- The current workflow has a known evidence-window mismatch; see the learning
  material and `docs/architecture.md` before making safety-related claims.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Backend `NotReady` | Check `index.json` and every indexed scenario file, then `kubectl describe pod` and backend logs. |
| PVC pending | Inspect `kubectl get storageclass` and PVC events. |
| `ImagePullBackOff` | Rebuild/load both `:local` images into the same named kind cluster. |
| Browser API fails | Rebuild frontend with empty `VITE_API_URL`; check frontend Nginx logs and backend Service endpoints. |
| Permission denied | Check volume ownership/`fsGroup` support and the backend's numeric UID. |
| Restart loses data | Confirm the volume is persistent and mounted at `/app/data`; a kind cluster is not a backup. |
