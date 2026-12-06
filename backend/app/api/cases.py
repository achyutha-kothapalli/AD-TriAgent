from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from app.api.dependencies import service
from app.models import CaseRecord, CaseReview, CommentCreate, CommentSubmission
from app.services.cases import now

router = APIRouter(prefix="/api/cases", tags=["cases"])


@router.get("/{case_id}", response_model=CaseRecord)
async def get_case(case_id: str, request: Request) -> CaseRecord:
    case = service(request, "cases").get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Triage this scenario before opening its case")
    return CaseRecord.model_validate(case)


@router.post("/{case_id}/comments", response_model=CommentSubmission)
async def add_comment(case_id: str, payload: CommentCreate, request: Request) -> CommentSubmission:
    cases = service(request, "cases")
    case = cases.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    comment = payload.model_dump()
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
    return CommentSubmission.model_validate({"case": case, "rule": rule})


@router.post("/{case_id}/review", response_model=CaseRecord)
async def record_case_review(case_id: str, payload: CaseReview, request: Request) -> CaseRecord:
    cases = service(request, "cases")
    case = cases.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.get("human_review", {}).get("status") != "pending":
        raise HTTPException(status_code=409, detail="This triage review has already been recorded")
    if payload.action == "approve" and payload.reviewer_role != "System owner":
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
            "reviewed_by": payload.reviewer,
            "reviewed_role": payload.reviewer_role,
            "note": payload.note,
        }
    )
    case["status"] = case_status
    cases.activity(
        case,
        "human_review",
        f"{payload.action.replace('_', ' ')}: {payload.note or 'no note'}",
        payload.reviewer,
    )
    cases.upsert(case_id, case)
    await service(request, "notifications").dispatch(case, case["activity"][-1])
    return CaseRecord.model_validate(case)
