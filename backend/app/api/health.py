from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import require_permission, service
from app.models import HealthStatus, ObservabilitySummary, Principal

router = APIRouter(tags=["system"])
AuditReadPrincipal = Annotated[Principal, Depends(require_permission("audit:read"))]
CaseReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]


@router.get("/health", response_model=HealthStatus)
async def health(request: Request) -> HealthStatus:
    return HealthStatus(
        status="ok",
        scenario_count=len(service(request, "scenarios").all()),
        case_store=service(request, "cases").backend_name,
        knowledge_graph=service(request, "graph").backend_name,
        investigation_guidance="approved-chunked-rag-documents",
    )


@router.get("/api/observability/summary", response_model=ObservabilitySummary)
async def observability_summary(
    request: Request, _: AuditReadPrincipal
) -> ObservabilitySummary:
    return service(request, "observer").summary()


@router.get("/api/investigation-sources")
async def investigation_sources(
    request: Request, _: CaseReadPrincipal
) -> dict:
    """Expose corpus provenance without hidden prompt context or credentials."""

    return service(request, "retriever").catalog()
