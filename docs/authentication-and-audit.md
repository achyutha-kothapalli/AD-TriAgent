# Authentication, RBAC, and audit provenance

## Security boundary

The default `AUTH_MODE=disabled` exists only for the local synthetic-data demo.
It grants a local demo identity so the original no-key workflow remains easy to
reproduce. Do not expose that mode to users or deploy it as a production service.

`AUTH_MODE=oidc` turns FastAPI into an OIDC resource server. Every API operation
except `/health` requires a bearer token. The backend validates the token signature
against the configured JWKS, issuer, audience, and accepted asymmetric algorithms;
the React client never makes an authorization decision.

```dotenv
AUTH_MODE=oidc
AUTH_ISSUER=https://issuer.example.com/tenant-or-pool
AUTH_AUDIENCE=api://ad-triagent
AUTH_JWKS_URL=https://issuer.example.com/keys
AUTH_ROLES_CLAIM=roles
AUTH_NAME_CLAIM=name
AUTH_JWT_ALGORITHMS=RS256,ES256
```

Set the actual values from the selected identity provider. The backend needs no
client secret: it validates access tokens with published signing keys. Keep issuer,
audience, JWKS URL, and role mapping consistent with the provider's API
registration.

## Browser sign-in

The React workspace uses authorization code with PKCE through `oidc-client-ts`.
Its configuration is compiled into the frontend image and is therefore public:

```dotenv
VITE_AUTH_MODE=oidc
VITE_OIDC_AUTHORITY=https://issuer.example.com/tenant-or-pool
VITE_OIDC_CLIENT_ID=public-spa-client-id
VITE_OIDC_SCOPE=openid profile email api://ad-triagent/access
```

Register the deployed UI URL as an exact redirect URI in the identity provider.
Do not put a client secret, database URL, LLM key, or webhook in any `VITE_*`
variable. The browser keeps the access token in session storage and sends it only
as an `Authorization: Bearer` request header. Build a new frontend image whenever
these public build-time settings change.

## Roles and permissions

Roles are normalized from the configurable JWT claim (`Safety Reviewer` becomes
`safety_reviewer`). Unknown roles have no permissions. Configure the IdP to issue
only these application roles:

| Role | Permissions |
| --- | --- |
| `viewer` | Read cases, scenario replay, rules, and approved guidance |
| `triage_operator` | Viewer permissions; submit telemetry through an approved profile; run triage; comment; test candidate rules |
| `safety_reviewer`, `perception_reviewer`, `prediction_reviewer`, `planning_reviewer`, `odd_reviewer` | Viewer permissions; comment; record non-approval review outcomes; test rules |
| `system_owner` | All above; approve a triage review, activate a passing rule, view audit events, and submit an explicitly simulated persona |

The backend, not a form field, determines identity in OIDC mode. A real comment's
author and role are derived from the bearer token. The persona checkbox remains a
developer demonstration feature, but only a `system_owner` may use it when OIDC is
enabled. Rule approval still requires a passing regression test before the owner
permission is considered.

## Audit events

The system records authentication/authorization denials and successful or
data-quality-rejected ingestion, triage, comment, review, rule-test, and rule-approval actions. Each event includes a UUID,
UTC timestamp, actor subject/name/roles, action, outcome, resource ID, correlation
ID, and a small allow-listed detail map. It intentionally excludes bearer tokens,
raw comment text, vehicle telemetry, and LLM content.

- JSON case-store deployments append to `data/runtime/audit_events.jsonl`.
- PostgreSQL case-store deployments append to `triage_audit_events`; run Alembic
  migration `20261217_01` before enabling the backend.
- `GET /api/audit` is restricted to `system_owner` through `audit:read`.
- Every response contains `X-Request-ID`, which links a client-visible request to
  its audit event and server logs.

The audit repository is separate from the case repository in this POC, so a
PostgreSQL deployment does not yet write case mutation and audit row in one shared
database transaction. The activity timeline and graph provenance remain redundant
case evidence. Before a sensitive production rollout, combine write and audit in a
single transactional unit or transactional outbox, establish retention/export and
immutability controls, and run a threat-model/access review.

## Provider and deployment checklist

1. Register a public SPA client with PKCE and exact redirect/logout URLs.
2. Register an API/resource audience and expose a delegated access scope.
3. Assign the documented application roles and configure `AUTH_ROLES_CLAIM`.
4. Configure backend OIDC metadata as deployment environment variables, not
   Terraform secrets or frontend variables.
5. Build the frontend with the public OIDC settings and deploy backend/frontend
   over HTTPS.
6. Verify a viewer receives `403` for triage and rule approval, while a system
   owner can approve only a tested rule.
7. Retrieve `/api/audit` as a system owner, retain the events under the customer's
   policy, and exercise an audit export/restore procedure.

For Microsoft Entra ID, register the API and SPA separately, expose the API scope,
and assign the application roles above to users or groups on the API enterprise
application. Configure the backend with the issuer, audience and JWKS URL actually
issued for the selected token version; test a real access token rather than
assuming an ID token has the right audience. The Terraform reference accepts
these public identity settings, but does not create Entra app registrations.
Secret delivery through Key Vault or AWS Secrets Manager is described in the
[infrastructure guide](../infra/README.md). Neither provider setup has been verified
by Terraform validation alone.
