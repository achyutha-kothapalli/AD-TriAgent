from fastapi import APIRouter, Request

from app.api.dependencies import service
from app.models import HealthStatus

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthStatus)
async def health(request: Request) -> HealthStatus:
    return HealthStatus(
        status="ok",
        scenario_count=len(service(request, "scenarios").all()),
        case_store=service(request, "cases").backend_name,
        knowledge_graph=service(request, "graph").backend_name,
        investigation_guidance="approved-chunked-rag-documents",
    )


@router.get("/api/observability/summary")
async def observability_summary(request: Request) -> dict:
    return service(request, "observer").summary()


@router.get("/api/investigation-sources")
async def investigation_sources(request: Request) -> dict:
    """Expose corpus provenance without hidden prompt context or credentials."""

    return service(request, "retriever").catalog()
