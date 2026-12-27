from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.dependencies import require_permission, service
from app.models import (
    HealthStatus,
    LivenessStatus,
    ObservabilitySummary,
    Principal,
    ReadinessComponent,
    ReadinessStatus,
)

router = APIRouter(tags=["system"])
AuditReadPrincipal = Annotated[Principal, Depends(require_permission("audit:read"))]
CaseReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]


@router.get("/live", response_model=LivenessStatus)
async def liveness() -> LivenessStatus:
    """Check only whether the process can respond; do not query dependencies."""

    return LivenessStatus()


@router.get("/health", response_model=HealthStatus)
async def health(request: Request) -> HealthStatus:
    return HealthStatus(
        status="ok",
        scenario_count=len(service(request, "scenarios").all()),
        case_store=service(request, "cases").backend_name,
        knowledge_graph=service(request, "graph").backend_name,
        investigation_guidance="approved-chunked-rag-documents",
    )


@router.get("/ready", response_model=ReadinessStatus)
async def readiness(request: Request) -> ReadinessStatus:
    """Verify core local dependencies without probing optional paid/outbound providers."""

    try:
        service(request, "scenarios").all()
        service(request, "cases").all()
        catalog = service(request, "retriever").catalog()
    except (OSError, RuntimeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Core triage state is unavailable",
        ) from error

    retrieval_degraded = bool(catalog.get("degraded"))
    components = [
        ReadinessComponent(
            name="scenario_repository",
            status="ready",
            detail="Scenario replay repository is readable.",
        ),
        ReadinessComponent(
            name="case_repository",
            status="ready",
            detail="Case repository is reachable.",
        ),
        ReadinessComponent(
            name="investigation_guidance",
            status="degraded" if retrieval_degraded else "ready",
            detail=(
                "Approved local retrieval fallback is serving guidance."
                if retrieval_degraded
                else "Configured investigation guidance is available."
            ),
        ),
    ]
    return ReadinessStatus(
        status="degraded" if retrieval_degraded else "ready",
        components=components,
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
