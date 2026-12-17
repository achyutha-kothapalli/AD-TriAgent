from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import request_id, require_permission, service
from app.models import CaseRecord, Principal, ScenarioPublic, ScenarioSummary

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])
CaseReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
TriagePrincipal = Annotated[Principal, Depends(require_permission("case:triage"))]


def public_scenario(scenario) -> ScenarioPublic:
    return ScenarioPublic.model_validate(scenario.model_dump(exclude={"labels"}))


@router.get("", response_model=list[ScenarioSummary])
async def list_scenarios(
    request: Request, _: CaseReadPrincipal
) -> list[ScenarioSummary]:
    repository = service(request, "scenarios")
    return [ScenarioSummary.model_validate(repository.public_summary(scenario)) for scenario in repository.all()]


@router.get("/{scenario_id}", response_model=ScenarioPublic)
async def get_scenario(
    scenario_id: str,
    request: Request,
    _: CaseReadPrincipal,
) -> ScenarioPublic:
    scenario = service(request, "scenarios").get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found. Generate the MetaDrive corpus first.")
    return public_scenario(scenario)


@router.post("/{scenario_id}/triage", response_model=CaseRecord)
async def triage_scenario(
    scenario_id: str,
    request: Request,
    principal: TriagePrincipal,
) -> CaseRecord:
    scenario = service(request, "scenarios").get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    quality = scenario.metadata.get("data_quality")
    if scenario.source == "customer_telemetry_adapter" and isinstance(quality, dict) and not quality.get(
        "triage_eligible", False
    ):
        raise HTTPException(
            status_code=409,
            detail="Customer scenario failed telemetry data-quality checks and cannot be triaged",
        )
    case = await service(request, "triage_workflow").run(scenario_id)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    service(request, "audit").record(
        principal,
        action="case.triage",
        resource_type="case",
        resource_id=case["id"],
        outcome="success",
        request_id=request_id(request),
        details={"scenario_id": scenario_id, "family": case["triage"]["primary_family"]},
    )
    return CaseRecord.model_validate(case)
