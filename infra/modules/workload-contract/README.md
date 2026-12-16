# Workload contract module

This provider-neutral module defines the operational contract shared by the AWS
and Azure roots: immutable backend/frontend images, application configuration,
tags, and guardrails.

It intentionally creates no cloud resources. Provider-specific roots compose it
with their own networking, container, storage, identity, and observability
resources. It enforces a single backend replica because the current application
persists case state and LangGraph checkpoints locally. PostgreSQL-based
persistence is a future prerequisite for backend horizontal scaling.
