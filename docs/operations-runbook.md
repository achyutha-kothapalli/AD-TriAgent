# Operations runbook

This runbook is a starting point for a synthetic-data deployment. Cloud paths,
identities, alert delivery, backup restoration and rollback must be verified in
the target environment before operating a customer system.

## Deployment and verification

1. Confirm the cloud account, region, environment, state backend, owner, cost
   budget and single-backend-replica guard. Review the infrastructure plan.
2. Publish and record immutable image digests using [cloud image release](cloud-image-release.md).
3. Apply the reviewed plan under the approved change process. Run required
   database and checkpoint schema setup with a separate migration identity.
4. Seed only the synthetic corpus and verify that the unprivileged process can
   read it and write runtime data. Check `/ready` and provider logs.
5. Authenticate using an authorized viewer and system owner. Confirm the viewer
   cannot approve rules, then process a synthetic case and inspect its audit trail.
6. Confirm retrieval degradation and model fallback are visible without changing
   the deterministic route or human-review requirement.

## Initial incident response

Record the time, deployed digest, scope and recent changes. If `/ready` fails,
inspect container health, storage permissions, database connectivity and provider
logs without copying secrets or customer data into a ticket. If retrieval is
degraded, verify whether local approved guidance or the explicit no-guidance state
is active. For model failure, confirm deterministic fallback and human review.
If the failure affects evidence, authorization, audit integrity or human approval,
stop the affected review workflow and escalate to the designated service owner.

## Rollback and recovery

Record the current and previous image digests, Terraform revision and database
schema revisions. Review backward compatibility before reverting images; an
image rollback does not undo a database migration or restore lost data. Restore
from an independently verified backup only under the data owner's recovery
procedure, then validate case, audit, checkpoint and provenance consistency.
Do not run two backend writers while these components remain single-writer.

## Operational evidence still required

Document successful provider deployments, measured latency and error rates,
role-denial tests, backup/restore drills, alert delivery, secret rotation, costs,
and the identities of designated owners. CI schema validation and synthetic
benchmarks are not substitutes for these exercises.
