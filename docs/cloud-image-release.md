# Publishing images for a cloud deployment

`.github/workflows/publish-cloud-images.yml` is an explicit, manually dispatched
development image-publishing workflow. It runs backend/frontend checks, builds
both images, scans them for fixable critical vulnerabilities, authenticates to
one cloud using GitHub OIDC, and publishes run-unique tags. The run summary records
image digests. It does not apply Terraform, migrate data, deploy, roll back, or
replace a review of the target environment.

## Configure the GitHub environment

Create the `cloud-dev` GitHub environment with deployment branch restrictions and
the required reviewers appropriate to your organization. Configure provider OIDC
trust specifically for this repository and environment, with least-privilege
registry push permissions. Never store long-lived cloud access keys in GitHub.

Public frontend configuration variables: `VITE_AUTH_MODE=oidc`,
`VITE_OIDC_AUTHORITY`, `VITE_OIDC_CLIENT_ID`, and `VITE_OIDC_SCOPE`. These values
are compiled into the browser image; never put application credentials in them.

Azure variables: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`,
`AZURE_REGISTRY` (ACR name without `.azurecr.io`) and `VITE_API_URL` (the public
backend URL). The identity needs permission to push the two ACR repositories.

AWS variables: `AWS_DEPLOY_ROLE_ARN`, `AWS_REGION`, `AWS_BACKEND_REPOSITORY`,
and `AWS_FRONTEND_REPOSITORY` (full ECR repository URLs). Leave `VITE_API_URL`
empty for the existing same-origin ALB routing. The role needs permission to
push to both repositories and authenticate to ECR.

## Release and rollback

Run the workflow against a reviewed commit and inspect test and scan results.
Copy both image digests from its summary into the selected cloud's untracked
Terraform inputs, then produce and review a plan. Apply only after verifying the
target subscription/account, state, costs, identity, and migration requirements.
Run `/ready`, OIDC role checks and a synthetic triage smoke test after deployment.
Keep the previous image digests and Terraform revision as rollback inputs; verify
database migration compatibility before rolling back. Follow the cloud operator's
incident and change-management process.

The first registry creation, image push and Azure frontend/backend URL bootstrap
remain operator steps. The pipeline has not been exercised in a cloud account and
does not yet implement automated release promotion or deployment. Scan results
are point-in-time indicators, not proof that an image is secure. Pin third-party
actions to reviewed full commit SHAs and configure dependency updates as part of
an organization-specific supply-chain policy.
