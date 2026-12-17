"""Authenticated customer telemetry intake using server-owned mapping profiles."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.dependencies import request_id, require_permission, service
from app.integrations.telemetry_adapter import TelemetryAdaptationError
from app.models import CustomerTelemetryPacket, Principal, TelemetryIngestionResult
from app.services.telemetry_ingestion import UnknownTelemetryProfileError

router = APIRouter(prefix="/api/ingestion", tags=["ingestion"])
IngestionPrincipal = Annotated[Principal, Depends(require_permission("scenario:ingest"))]


@router.post("/{profile_id}/events", response_model=TelemetryIngestionResult)
async def ingest_telemetry(
    profile_id: str,
    payload: CustomerTelemetryPacket,
    request: Request,
    principal: IngestionPrincipal,
) -> TelemetryIngestionResult:
    try:
        result = service(request, "ingestion").ingest(profile_id, payload.root)
    except UnknownTelemetryProfileError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except TelemetryAdaptationError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error

    service(request, "audit").record(
        principal,
        action="scenario.ingest",
        resource_type="scenario",
        resource_id=result.scenario_id,
        outcome="success" if result.stored else "failure",
        request_id=request_id(request),
        details={
            "profile_id": result.profile_id,
            "stored": result.stored,
            "triage_eligible": result.quality.triage_eligible,
            "quality_issue_count": len(result.quality.issues),
        },
    )
    return result
