from fastapi import APIRouter, HTTPException, Request

from app.api.dependencies import service
from app.models import CaseRecord, ScenarioPublic, ScenarioSummary

router = APIRouter(prefix="/api/scenarios", tags=["scenarios"])


def public_scenario(scenario) -> ScenarioPublic:
    return ScenarioPublic.model_validate(scenario.model_dump(exclude={"labels"}))


@router.get("", response_model=list[ScenarioSummary])
async def list_scenarios(request: Request) -> list[ScenarioSummary]:
    repository = service(request, "scenarios")
    return [ScenarioSummary.model_validate(repository.public_summary(scenario)) for scenario in repository.all()]


@router.get("/{scenario_id}", response_model=ScenarioPublic)
async def get_scenario(scenario_id: str, request: Request) -> ScenarioPublic:
    scenario = service(request, "scenarios").get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found. Generate the MetaDrive corpus first.")
    return public_scenario(scenario)


@router.post("/{scenario_id}/triage", response_model=CaseRecord)
async def triage_scenario(scenario_id: str, request: Request) -> CaseRecord:
    scenario = service(request, "scenarios").get(scenario_id)
    if scenario is None:
        raise HTTPException(status_code=404, detail="Scenario not found")
    case = await service(request, "triage_workflow").run(scenario_id)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    return CaseRecord.model_validate(case)
