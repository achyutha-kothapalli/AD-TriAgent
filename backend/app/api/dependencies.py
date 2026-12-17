"""Small FastAPI dependencies shared across route modules."""

from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.models import Principal
from app.services.authorization import AuthenticationError

bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def service(request: Request, name: str) -> Any:
    """Return a lifespan-owned service without leaking construction into routes."""

    return getattr(request.app.state, name)


def request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def record_authorization_event(
    request: Request,
    principal: Principal,
    outcome: str,
    permission: str | None = None,
) -> None:
    details: dict[str, str | None] = {"path": request.url.path}
    if permission:
        details["permission"] = permission
    service(request, "audit").record(
        principal,
        action="authorization",
        resource_type="api",
        resource_id=request.url.path,
        outcome=outcome,
        request_id=request_id(request),
        details=details,
    )


async def current_principal(
    request: Request,
    credentials: BearerCredentials,
) -> Principal:
    try:
        return service(request, "authorizer").authenticate(
            credentials.credentials if credentials else None
        )
    except AuthenticationError as error:
        anonymous = Principal(
            subject="anonymous",
            display_name="Anonymous",
            roles=[],
            auth_mode="oidc",
        )
        record_authorization_event(request, anonymous, "denied")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


def require_permission(permission: str):
    authenticated_principal = Annotated[Principal, Depends(current_principal)]

    async def permission_dependency(
        request: Request, principal: authenticated_principal
    ) -> Principal:
        if not service(request, "authorizer").allows(principal, permission):
            record_authorization_event(request, principal, "denied", permission)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission}",
            )
        return principal

    return permission_dependency
