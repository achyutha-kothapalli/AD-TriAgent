# Reference architecture and engineering standards

## Decision-support contract

AD-TriAgent is a human-governed disengagement review system. Deterministic
telemetry selects the preliminary failure family. Retrieval and model output
provide advisory context; neither can determine root cause, change routing,
declare compliance, approve safety, or activate a rule. Rule activation is an
authorized owner action after a passing regression test.

## Logical architecture

```mermaid
flowchart LR
    Reviewer["Human reviewer / system owner"] --> UI["React review workspace"]
    UI -->|"OIDC access token"| API["FastAPI and RBAC"]
    API --> Workflow["LangGraph workflow"]
    Workflow --> Evidence["Deterministic evidence"]
    Workflow --> Retrieval["Approved RAG corpus"]
    Workflow --> Model["Optional LLM explanation"]
    Workflow --> Gate["Human review gate"]
    Workflow --> Checkpoints["SQLite or PostgreSQL checkpoints"]
    API --> Cases["JSON or PostgreSQL cases"]
    API --> Graph["Single-writer provenance graph"]
    API --> Audit["Redacted audit repository"]
    Workflow --> Logs["Redacted node events / optional MLflow"]
```

The API owns authorization and data access. The browser does not receive
provider credentials. The model and retrieval service receive only the approved
context permitted by their contracts. Checkpoints and case documents may contain
sensitive context; redacted logs are a different data class.

## Provider mapping

| Capability | Azure reference | AWS reference |
| --- | --- | --- |
| Runtime | Container Apps | ECS Fargate |
| Registry | ACR | ECR |
| POC file storage | Azure Files | EFS |
| Provider secret reference | Key Vault and managed identity | Secrets Manager and ECS execution role |
| Container logs | Log Analytics | CloudWatch Logs |
| Model integration | Azure OpenAI adapter | OpenAI-compatible provider; Bedrock is not implemented |
| Retrieval | Local TF-IDF or external Qdrant | Local TF-IDF or external Qdrant |

The providers use independent Terraform roots and state. Selecting one provider
does not provide cross-cloud replication or automatic failover. Provider resource
configuration and local validation are not evidence of a deployed service.

## Reusable engineering standards

1. Define versioned, validated interfaces and an explicit human decision owner.
2. Keep provider credentials server-side; assign separate runtime, registry and
   deployment identities. Protect Terraform state as sensitive infrastructure data.
3. Keep document approval, provenance and citations with every RAG corpus version.
4. Evaluate deterministic routing, retrieval and model explanations separately;
   maintain reviewed labels, sample sizes and failure analysis for release decisions.
5. Propagate correlation identifiers and export only approved telemetry fields.
6. Publish immutable artifacts, review infrastructure plans and validate rollback.
7. Record operational assumptions, single-writer limits and unresolved risks in ADRs.
8. Never expose the disabled-auth demo to public users or real customer data.

## Architecture review questions

- What is authoritative, what is advisory, and who makes the final decision?
- What happens during retrieval, model, identity provider, storage or network failure?
- Which component owns each piece of state, and what happens on restart or concurrency?
- Which identity can read each data class, secret and infrastructure state file?
- What evidence supports quality and recovery claims; what has not been tested?
- What are the budget drivers, retention settings, exit strategy and rollback limits?

Use the [decision log](decision-log.md), [persistence guide](persistence.md),
[cloud release guide](cloud-image-release.md), and [operations runbook](operations-runbook.md)
to make and review concrete changes.
