from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.api.dependencies import request_id, require_permission, service
from app.models import (
    CasePage,
    CaseQuery,
    CaseRecord,
    CaseReview,
    CommentCreate,
    CommentSubmission,
    FailureFamily,
    Principal,
)
from app.services.cases import now

router = APIRouter(prefix="/api/cases", tags=["cases"])
CaseReadPrincipal = Annotated[Principal, Depends(require_permission("case:read"))]
CommentPrincipal = Annotated[Principal, Depends(require_permission("case:comment"))]
ReviewPrincipal = Annotated[Principal, Depends(require_permission("case:review"))]


@router.get("", response_model=CasePage)
async def list_cases(
    request: Request,
    _: CaseReadPrincipal,
    status_filter: Annotated[str | None, Query(alias="status", min_length=1, max_length=80)] = None,
    primary_family: FailureFamily | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
) -> CasePage:
    try:
        query = CaseQuery(
            status=status_filter,
            primary_family=primary_family,
            limit=limit,
            cursor=cursor,
        )
        return service(request, "cases").list_page(query)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/{case_id}", response_model=CaseRecord)
async def get_case(
    case_id: str,
    request: Request,
    _: CaseReadPrincipal,
) -> CaseRecord:
    case = service(request, "cases").get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Triage this scenario before opening its case")
    return CaseRecord.model_validate(case)


@router.post("/{case_id}/comments", response_model=CommentSubmission)
async def add_comment(
    case_id: str,
    payload: CommentCreate,
    request: Request,
    principal: CommentPrincipal,
) -> CommentSubmission:
    cases = service(request, "cases")
    case = cases.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    authorizer = service(request, "authorizer")
    if authorizer.enforced and payload.is_simulated_persona and not authorizer.allows(
        principal, "persona:simulate"
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a system owner may submit a simulated persona comment in OIDC mode",
        )
    comment = payload.model_dump()
    if authorizer.enforced and not payload.is_simulated_persona:
        comment["author"] = principal.display_name
        comment["role"] = authorizer.primary_role_label(principal)
    comment["authored_by"] = principal.subject
    comment.update({"id": f"comment-{uuid4().hex[:10]}", "at": now()})
    case["comments"].append(comment)
    comment_node = service(request, "graph").record_comment(case_id, comment)
    rule = service(request, "rules").propose(case, comment)
    case["rules"].append(rule)
    service(request, "graph").record_rule(rule, case_id, comment_node)
    cases.activity(case, "comment", comment["body"], comment["author"])
    cases.activity(case, "rule_candidate", f"Created candidate {rule['id']}", "Rule miner")
    cases.upsert(case_id, case)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    service(request, "audit").record(
        principal,
        action="case.comment",
        resource_type="case",
        resource_id=case_id,
        outcome="success",
        request_id=request_id(request),
        details={"comment_id": comment["id"], "simulated_persona": comment["is_simulated_persona"]},
    )
    return CommentSubmission.model_validate({"case": case, "rule": rule})


@router.post("/{case_id}/review", response_model=CaseRecord)
async def record_case_review(
    case_id: str,
    payload: CaseReview,
    request: Request,
    principal: ReviewPrincipal,
) -> CaseRecord:
    cases = service(request, "cases")
    case = cases.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.get("human_review", {}).get("status") != "pending":
        raise HTTPException(status_code=409, detail="This triage review has already been recorded")
    authorizer = service(request, "authorizer")
    if payload.action == "approve" and (
        not authorizer.allows(principal, "case:review:approve")
        or (not authorizer.enforced and payload.reviewer_role != "System owner")
    ):
        raise HTTPException(status_code=403, detail="Only the system owner can approve a triage review")
    status_by_action = {
        "approve": ("approved", "triage_reviewed"),
        "request_more_evidence": ("needs_more_evidence", "needs_more_evidence"),
        "reject": ("rejected", "triage_rejected"),
    }
    review_status, case_status = status_by_action[payload.action]
    case["human_review"].update(
        {
            "status": review_status,
            "reviewed_by": (
                principal.display_name if authorizer.enforced else payload.reviewer
            ),
            "reviewed_role": (
                authorizer.primary_role_label(principal)
                if authorizer.enforced
                else payload.reviewer_role
            ),
            "note": payload.note,
        }
    )
    case["status"] = case_status
    cases.activity(
        case,
        "human_review",
        f"{payload.action.replace('_', ' ')}: {payload.note or 'no note'}",
        principal.display_name if authorizer.enforced else payload.reviewer,
    )
    cases.upsert(case_id, case)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    service(request, "audit").record(
        principal,
        action=f"case.review.{payload.action}",
        resource_type="case",
        resource_id=case_id,
        outcome="success",
        request_id=request_id(request),
        details={"review_status": review_status},
    )
    return CaseRecord.model_validate(case)
