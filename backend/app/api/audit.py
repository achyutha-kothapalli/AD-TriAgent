"""Owner-visible audit event access; detailed evidence remains in case records."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies import require_permission, service
from app.models import AuditEvent, Principal

router = APIRouter(prefix="/api/audit", tags=["audit"])
AuditReadPrincipal = Annotated[Principal, Depends(require_permission("audit:read"))]


@router.get("", response_model=list[AuditEvent])
async def recent_events(
    request: Request,
    _: AuditReadPrincipal,
    resource_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditEvent]:
    return service(request, "audit").recent(resource_id, limit)
