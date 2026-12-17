# Engineering decision log

| Decision | Why | Revisit when |
| --- | --- | --- |
| Deterministic routing decides; LLM explains | A safety review needs reproducible, inspectable evidence. | A validated, governed model-based classifier has been evaluated against approved data. |
| LangGraph workflow with explicit human gate | Makes state, review route, and hand-off visible rather than hiding them in chat. | Workflow requires branching/interrupts across multiple systems. |
| NetworkX + JSON provenance baseline | Zero infrastructure for a 30-case POC; graph relationships remain inspectable. | A selected alternate backend has passed contract and migration parity tests. |
| Parallel RelateDB provenance backend | Demonstrates embedded Cypher persistence and graph constraints without risking the working baseline. Exactly one backend is selected at startup; no normal dual writes. | A shared multi-worker/multi-replica deployment requires a client/server datastore. |
| SQLite checkpoints locally | Durable restart recovery with no service dependency. | Multiple workers or sensitive production data require PostgreSQL and encryption/access control. |
| Optional PostgreSQL JSONB case store | Preserves the version-tolerant case contract while adding durable, indexable case persistence and operator-owned migrations. | Checkpointer, provenance graph, and workload concurrency are ready for a shared multi-replica deployment. |
| Provider-neutral OIDC with server-side RBAC | Keeps the local no-key demo simple while making a hosted deployment enforce identity, API audience, role permissions, and owner-only decisions. | A customer identity provider requires custom claim transformation or stronger tenant-specific policy. |
| Redacted append-only audit repository | Captures actor, authorization outcome, decision action, resource, and request ID without storing tokens, comment text, telemetry, or prompts. | Case mutation and audit write need one shared transaction/outbox plus customer-defined retention/immutability controls. |
| Profile-driven telemetry adapter and controlled runtime overlay | Customer integration is explicit and testable without coupling the product to one vendor. Server-owned profiles, an explicit quality gate, and an atomic overlay prevent incomplete packets from entering triage. | A stable source system warrants a maintained API connector, schema registry, queue, tenant isolation, and governed retention. |
