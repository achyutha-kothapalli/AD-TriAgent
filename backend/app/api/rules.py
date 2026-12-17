from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import request_id, require_permission, service
from app.models import Principal, RuleApproval, RuleRecord

router = APIRouter(prefix="/api", tags=["rules"])
CaseReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
RuleTestPrincipal = Annotated[Principal, Depends(require_permission("rule:test"))]
RuleApprovalPrincipal = Annotated[Principal, Depends(require_permission("rule:approve"))]


def find_rule(cases, rule_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    for case in cases.all():
        for rule in case.get("rules", []):
            if rule["id"] == rule_id:
                return case, rule
    return None


@router.post("/rules/{rule_id}/test", response_model=RuleRecord)
async def test_rule(
    rule_id: str,
    request: Request,
    principal: RuleTestPrincipal,
) -> RuleRecord:
    cases = service(request, "cases")
    located = find_rule(cases, rule_id)
    if located is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    case, rule = located
    test = service(request, "rules").test(rule, service(request, "scenarios").all())
    rule["test"] = test
    rule["status"] = "tested"
    service(request, "graph").update_rule(rule)
    cases.activity(
        case,
        "rule_test",
        f"Regression test: precision {test['precision']}, recall {test['recall']}",
        "Rule miner",
    )
    cases.upsert(case["id"], case)
    service(request, "audit").record(
        principal,
        action="rule.test",
        resource_type="rule",
        resource_id=rule_id,
        outcome="success",
        request_id=request_id(request),
        details={"passed": test["passed"], "case_id": case["id"]},
    )
    return RuleRecord.model_validate(rule)


@router.post("/rules/{rule_id}/approve", response_model=RuleRecord)
async def approve_rule(
    rule_id: str,
    payload: RuleApproval,
    request: Request,
    principal: RuleApprovalPrincipal,
) -> RuleRecord:
    cases = service(request, "cases")
    located = find_rule(cases, rule_id)
    if located is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    case, rule = located
    if not rule.get("test", {}).get("passed"):
        raise HTTPException(status_code=409, detail="A rule needs a passing regression test before approval")
    rule["status"] = "active"
    authorizer = service(request, "authorizer")
    rule["approved_by"] = principal.display_name if authorizer.enforced else payload.owner
    rule["approval_note"] = payload.note
    service(request, "graph").update_rule(rule)
    cases.activity(
        case,
        "rule_approved",
        f"Approved {rule_id}: {payload.note or 'no note'}",
        principal.display_name if authorizer.enforced else payload.owner,
    )
    cases.upsert(case["id"], case)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    service(request, "audit").record(
        principal,
        action="rule.approve",
        resource_type="rule",
        resource_id=rule_id,
        outcome="success",
        request_id=request_id(request),
        details={"case_id": case["id"], "test_passed": True},
    )
    return RuleRecord.model_validate(rule)


@router.get("/rules", response_model=list[RuleRecord])
async def list_rules(
    request: Request, _: CaseReadPrincipal
) -> list[RuleRecord]:
    return [
        RuleRecord.model_validate(rule)
        for case in service(request, "cases").all()
        for rule in case.get("rules", [])
    ]


@router.get("/knowledge-graph")
async def knowledge_graph(
    request: Request, _: CaseReadPrincipal
) -> dict:
    return service(request, "graph").snapshot()
