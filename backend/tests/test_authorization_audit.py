from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.config import Settings
from app.models import AuditEvent, Principal
from app.persistence.audit_schema import metadata
from app.services.audit import JsonAuditRepository, PostgresAuditRepository
from app.services.authorization import AuthenticationError, Authorizer


@lru_cache
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class StaticJwks:
    def get_signing_key_from_jwt(self, _: str):
        return type("ResolvedSigningKey", (), {"key": signing_key().public_key()})()


def oidc_authorizer() -> Authorizer:
    authorizer = Authorizer(
        Settings(
            auth_mode="oidc",
            auth_issuer="https://identity.example.test",
            auth_audience="triagent-api",
            auth_jwks_url="https://identity.example.test/keys",
            auth_jwt_algorithms="RS256",
        )
    )
    authorizer._jwks = StaticJwks()
    return authorizer


def token(roles: list[str]) -> str:
    return jwt.encode(
        {
            "sub": "user-123",
            "name": "Ava Safety",
            "roles": roles,
            "iss": "https://identity.example.test",
            "aud": "triagent-api",
        },
        signing_key(),
        algorithm="RS256",
    )


def test_oidc_authorizer_verifies_claims_and_maps_permissions() -> None:
    authorizer = oidc_authorizer()

    principal = authorizer.authenticate(token(["Safety Reviewer", "viewer"]))

    assert principal.subject == "user-123"
    assert principal.roles == ["safety_reviewer", "viewer"]
    assert authorizer.allows(principal, "case:comment")
    assert not authorizer.allows(principal, "rule:approve")
    assert authorizer.primary_role_label(principal) == "Safety reviewer"
    operator = authorizer.authenticate(token(["Triage Operator"]))
    assert authorizer.allows(operator, "scenario:ingest")


def test_oidc_authorizer_rejects_missing_or_wrong_audience_tokens() -> None:
    authorizer = oidc_authorizer()

    with pytest.raises(AuthenticationError, match="required"):
        authorizer.authenticate(None)
    invalid = jwt.encode(
        {"sub": "user-123", "iss": "https://identity.example.test", "aud": "other-api"},
        signing_key(),
        algorithm="RS256",
    )
    with pytest.raises(AuthenticationError, match="validation"):
        authorizer.authenticate(invalid)


def test_oidc_settings_reject_symmetric_jwt_algorithms() -> None:
    with pytest.raises(ValueError, match="asymmetric"):
        Settings(
            auth_mode="oidc",
            auth_issuer="https://identity.example.test",
            auth_audience="triagent-api",
            auth_jwks_url="https://identity.example.test/keys",
            auth_jwt_algorithms="HS256",
        )


def test_disabled_authorizer_retains_the_local_demo_workflow() -> None:
    principal = Authorizer(Settings(auth_mode="disabled")).authenticate(None)

    assert principal.auth_mode == "disabled"
    assert Authorizer(Settings(auth_mode="disabled")).allows(principal, "rule:approve")


def audit_principal() -> Principal:
    return Principal(
        subject="owner-123",
        display_name="Sam Owner",
        roles=["system_owner"],
        auth_mode="oidc",
    )


def test_json_audit_repository_is_append_only_and_filters_by_resource(tmp_path: Path) -> None:
    repository = JsonAuditRepository(tmp_path / "audit_events.jsonl")
    first = repository.record(
        audit_principal(),
        action="case.review.approve",
        resource_type="case",
        resource_id="case-001",
        outcome="success",
        request_id="req-001",
        details={"review_status": "approved"},
    )
    repository.record(
        audit_principal(),
        action="rule.approve",
        resource_type="rule",
        resource_id="rule-001",
        outcome="success",
        request_id="req-002",
    )

    assert repository.recent("case-001", limit=10) == [first]
    assert "Sam Owner" in repository.path.read_text(encoding="utf-8")


def test_postgres_audit_repository_contract_uses_sqlite_only_for_unit_testing() -> None:
    repository = PostgresAuditRepository("sqlite+pysqlite:///:memory:")
    metadata.create_all(repository.engine)
    event = repository.record(
        audit_principal(),
        action="rule.test",
        resource_type="rule",
        resource_id="rule-001",
        outcome="success",
        request_id="req-003",
        details={"passed": True},
    )

    assert repository.recent("rule-001", limit=10) == [event]
    repository.close()


@dataclass
class RecordingAudit:
    events: list[AuditEvent] = field(default_factory=list)
    backend_name: str = "test"

    def record(self, principal: Principal, **kwargs) -> AuditEvent:
        event = AuditEvent(
            id=f"audit-{len(self.events) + 1}",
            at="2026-12-17T00:00:00+00:00",
            actor_subject=principal.subject,
            actor_name=principal.display_name,
            actor_roles=principal.roles,
            **kwargs,
        )
        self.events.append(event)
        return event

    def recent(self, resource_id: str | None, limit: int) -> list[AuditEvent]:
        return self.events[:limit]

    def close(self) -> None:
        return None


class ViewerAuthorizer:
    enforced = True

    def authenticate(self, _: str | None) -> Principal:
        return Principal(
            subject="viewer-123",
            display_name="Read Only",
            roles=["viewer"],
            auth_mode="oidc",
        )

    def allows(self, principal: Principal, permission: str) -> bool:
        return permission == "case:read" and "viewer" in principal.roles


def test_api_denies_viewer_triage_before_scenario_lookup() -> None:
    from app.main import app

    with TestClient(app) as client:
        client.app.state.authorizer = ViewerAuthorizer()
        client.app.state.audit = RecordingAudit()

        response = client.post("/api/scenarios/not-a-real-scenario/triage")

        assert response.status_code == 403
        assert response.headers["X-Request-ID"].startswith("req-")
        assert client.app.state.audit.events[0].outcome == "denied"
        assert client.app.state.audit.events[0].details["permission"] == "case:triage"


def test_api_denies_viewer_ingestion_before_packet_processing() -> None:
    from app.main import app

    with TestClient(app) as client:
        client.app.state.authorizer = ViewerAuthorizer()
        client.app.state.audit = RecordingAudit()

        response = client.post("/api/ingestion/urban-delivery-fleet/events", json={})

        assert response.status_code == 403
        assert client.app.state.audit.events[0].outcome == "denied"
        assert client.app.state.audit.events[0].details["permission"] == "scenario:ingest"
