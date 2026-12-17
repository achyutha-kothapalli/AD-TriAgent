"""Provider-neutral OIDC authentication and role-based authorization."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

import jwt
from jwt import InvalidTokenError, PyJWKClient
from jwt.exceptions import PyJWKClientError

from app.config import Settings
from app.models import Principal

ROLE_LABELS = {
    "system_owner": "System owner",
    "triage_operator": "Triage operator",
    "safety_reviewer": "Safety reviewer",
    "perception_reviewer": "Perception/localization expert",
    "prediction_reviewer": "Prediction/interaction expert",
    "planning_reviewer": "Planning/control expert",
    "odd_reviewer": "ODD/platform/handover expert",
    "viewer": "Viewer",
}

ROLE_PERMISSIONS = {
    "viewer": {"case:read"},
    "triage_operator": {
        "case:read",
        "case:triage",
        "case:comment",
        "rule:test",
        "scenario:ingest",
    },
    "safety_reviewer": {"case:read", "case:comment", "case:review", "rule:test"},
    "perception_reviewer": {"case:read", "case:comment", "case:review", "rule:test"},
    "prediction_reviewer": {"case:read", "case:comment", "case:review", "rule:test"},
    "planning_reviewer": {"case:read", "case:comment", "case:review", "rule:test"},
    "odd_reviewer": {"case:read", "case:comment", "case:review", "rule:test"},
    "system_owner": {
        "case:read",
        "case:triage",
        "scenario:ingest",
        "case:comment",
        "case:review",
        "case:review:approve",
        "rule:test",
        "rule:approve",
        "audit:read",
        "persona:simulate",
    },
}

ROLE_ORDER = tuple(ROLE_LABELS)


class AuthenticationError(Exception):
    """Bearer token is absent, expired, malformed, or unsuitable for this API."""


def normalize_role(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def role_values(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    return []


class Authorizer:
    """Verify OIDC tokens and evaluate centrally defined least-privilege roles."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.enforced = settings.auth_mode == "oidc"
        self._jwks = PyJWKClient(settings.auth_jwks_url) if self.enforced else None

    def authenticate(self, token: str | None) -> Principal:
        if not self.enforced:
            return Principal(
                subject="local-demo",
                display_name="Local demo user",
                roles=list(ROLE_ORDER),
                auth_mode="disabled",
            )
        if not token:
            raise AuthenticationError("A bearer token is required")
        try:
            assert self._jwks is not None
            signing_key = self._jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=self._algorithms(),
                audience=self.settings.auth_audience,
                issuer=self.settings.auth_issuer,
            )
        except (InvalidTokenError, PyJWKClientError, ValueError, KeyError) as error:
            raise AuthenticationError("Bearer token validation failed") from error

        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise AuthenticationError("Bearer token has no subject claim")
        display_name = claims.get(self.settings.auth_name_claim)
        name = display_name if isinstance(display_name, str) and display_name.strip() else subject
        roles = [normalize_role(value) for value in role_values(claims.get(self.settings.auth_roles_claim))]
        return Principal(
            subject=subject,
            display_name=name,
            roles=list(dict.fromkeys(roles)),
            auth_mode="oidc",
        )

    def allows(self, principal: Principal, permission: str) -> bool:
        return any(permission in ROLE_PERMISSIONS.get(role, set()) for role in principal.roles)

    def primary_role_label(self, principal: Principal) -> str:
        for role in ROLE_ORDER:
            if role in principal.roles:
                return ROLE_LABELS[role]
        return "Unassigned reviewer"

    def _algorithms(self) -> list[str]:
        return [value.strip() for value in self.settings.auth_jwt_algorithms.split(",") if value.strip()]
