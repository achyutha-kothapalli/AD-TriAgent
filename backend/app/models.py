from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel


class ApiModel(BaseModel):
    """Permissive API-boundary base while POC persistence remains JSON-backed.

    Extra fields are retained so a newer server can preserve provenance written by
    an older version during incremental migrations.
    """

    model_config = ConfigDict(extra="allow")


class FailureFamily(str, Enum):
    SAFETY_CONFLICT = "safety_conflict"
    PERCEPTION_LOCALIZATION = "perception_localization"
    PREDICTION_INTERACTION = "prediction_interaction"
    PLANNING_CONTROL = "planning_control"
    ODD_HANDOVER = "odd_handover"


class RuleStatus(str, Enum):
    CANDIDATE = "candidate"
    TESTED = "tested"
    ACTIVE = "active"
    REJECTED = "rejected"


class Principal(ApiModel):
    """Authenticated server-side identity used for authorization and provenance."""

    subject: str
    display_name: str
    roles: list[str] = Field(default_factory=list)
    auth_mode: Literal["disabled", "oidc"]


class AuditEvent(ApiModel):
    id: str
    at: str
    actor_subject: str
    actor_name: str
    actor_roles: list[str] = Field(default_factory=list)
    action: str
    resource_type: str
    resource_id: str | None = None
    outcome: Literal["success", "denied", "failure"]
    request_id: str | None = None
    details: dict[str, str | int | float | bool | None] = Field(default_factory=dict)


class CommentCreate(ApiModel):
    author: str = Field(min_length=2, max_length=80)
    role: str = Field(min_length=2, max_length=120)
    body: str = Field(min_length=4, max_length=4000)
    is_simulated_persona: bool = False


class RuleApproval(ApiModel):
    owner: str = Field(min_length=2, max_length=80)
    note: str = Field(default="", max_length=1000)


class CaseReview(ApiModel):
    reviewer: str = Field(min_length=2, max_length=80)
    reviewer_role: str = Field(min_length=2, max_length=120)
    action: Literal["approve", "request_more_evidence", "reject"]
    note: str = Field(default="", max_length=1000)


class VehicleState(ApiModel):
    id: str
    kind: str = "vehicle"
    x: float
    y: float
    heading: float = 0.0
    speed_mps: float = 0.0
    color: str = "#8bc7ff"


class ReplayFrame(ApiModel):
    index: int
    timestamp_s: float
    ego: VehicleState
    actors: list[VehicleState] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    alerts: list[str] = Field(default_factory=list)


class RoadLane(ApiModel):
    """Static lane geometry extracted from the MetaDrive procedural road network."""

    id: str
    polygon: list[list[float]]
    centerline: list[list[float]]
    width_m: float


class ScenarioRecord(ApiModel):
    id: str
    title: str
    source: str
    metadata: dict[str, Any]
    event_frame: int
    sampling_hz: int = 10
    frames: list[ReplayFrame]
    road_geometry: list[RoadLane] = Field(default_factory=list)
    labels: dict[str, Any] = Field(default_factory=dict)


class ScenarioSummary(ApiModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    source: str
    event_frame: int
    metadata: dict[str, Any]


class ScenarioPublic(ScenarioSummary):
    sampling_hz: int
    frames: list[ReplayFrame]
    road_geometry: list[RoadLane] = Field(default_factory=list)


class EvidenceItem(ApiModel):
    metric: str
    value: float
    unit: str


class RuleTestResult(ApiModel):
    corpus_size: int
    support: int
    false_positives: int
    precision: float
    recall: float
    passed: bool


class RuleRecord(ApiModel):
    id: str
    version: int
    status: RuleStatus
    family: str
    definition: str
    test: RuleTestResult | None = None
    approved_by: str | None = None
    approval_note: str | None = None
    provenance: dict[str, Any] | None = None


class InvestigationDirection(ApiModel):
    text: str
    source_id: str
    passage_id: str | None = None


class InvestigationSource(ApiModel):
    id: str
    title: str
    publisher: str
    url: str
    summary: str
    reuse_basis: str
    limitations: str
    relevance_score: float


class RetrievedPassage(ApiModel):
    id: str
    document_id: str
    heading: str
    text: str
    checksum: str
    relevance_score: float


class InvestigationGuidance(ApiModel):
    status: Literal["available", "disabled", "no_match", "unavailable"]
    retrieval_method: str
    decision_boundary: str
    degraded: bool = False
    degradation_reason: str | None = None
    directions: list[InvestigationDirection] = Field(default_factory=list)
    sources: list[InvestigationSource] = Field(default_factory=list)
    retrieved_passages: list[RetrievedPassage] = Field(default_factory=list)
    corpus_id: str | None = None
    corpus_version: str | None = None
    query_terms: list[str] = Field(default_factory=list)


class NarrativeProvenance(ApiModel):
    source: str
    model: str | None = None
    provider: Literal["openai", "openai_compatible", "azure_openai"] | None = None
    fallback_reason: str | None = None


class ExpertInvestigationBrief(ApiModel):
    """A bounded specialist task packet prepared from server-authoritative context.

    The packet is deliberately advisory: it can focus a human investigation, but
    cannot alter routing, establish root cause, or approve a rule.
    """

    agent_id: Literal[
        "safety_specialist",
        "perception_specialist",
        "prediction_specialist",
        "planning_specialist",
        "odd_handover_specialist",
    ]
    role: str
    family: FailureFamily
    selection_basis: Literal["primary_family", "contributing_factor"]
    objective: str
    evidence_focus: list[EvidenceItem] = Field(default_factory=list)
    investigation_questions: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    decision_boundary: str


class TriageResult(ApiModel):
    primary_family: str
    primary_family_label: str
    severity: str
    confidence: float
    evidence: list[EvidenceItem]
    contributing_factors: list[str] = Field(default_factory=list)
    active_rules: list[RuleRecord] = Field(default_factory=list)
    narrative: str
    narrative_provenance: NarrativeProvenance | None = None
    investigation_guidance: InvestigationGuidance | None = None
    expert_briefs: list[ExpertInvestigationBrief] = Field(default_factory=list)


class ActivityRecord(ApiModel):
    id: str
    at: str
    kind: str
    actor: str
    message: str


class CommentRecord(CommentCreate):
    id: str
    at: str


class HumanReview(ApiModel):
    status: str
    required: bool
    reviewers: list[str]
    decision_boundary: str
    reviewed_by: str | None = None
    reviewed_role: str | None = None
    note: str | None = None


class WorkflowMetadata(ApiModel):
    engine: str
    state: str
    review_route: list[str]


class CaseRecord(ApiModel):
    id: str
    scenario_id: str
    scenario_title: str
    status: str
    created_at: str
    triage: TriageResult
    comments: list[CommentRecord] = Field(default_factory=list)
    rules: list[RuleRecord] = Field(default_factory=list)
    activity: list[ActivityRecord] = Field(default_factory=list)
    workflow: WorkflowMetadata | None = None
    human_review: HumanReview | None = None


class CaseQuery(ApiModel):
    """Bounded, keyset-paginated filters for the operational case queue."""

    status: str | None = Field(default=None, min_length=1, max_length=80)
    primary_family: FailureFamily | None = None
    limit: int = Field(default=25, ge=1, le=100)
    cursor: str | None = Field(default=None, min_length=1, max_length=512)


class CaseSummary(ApiModel):
    id: str
    scenario_id: str
    scenario_title: str
    status: str
    created_at: str
    primary_family: FailureFamily | None = None
    severity: str | None = None
    human_review_status: str | None = None


class CasePage(ApiModel):
    items: list[CaseSummary] = Field(default_factory=list)
    next_cursor: str | None = None


class CommentSubmission(ApiModel):
    case: CaseRecord
    rule: RuleRecord


class LivenessStatus(ApiModel):
    status: Literal["ok"] = "ok"


class HealthStatus(ApiModel):
    status: Literal["ok"]
    scenario_count: int
    case_store: str
    knowledge_graph: str
    investigation_guidance: str


class ReadinessComponent(ApiModel):
    name: Literal["scenario_repository", "case_repository", "investigation_guidance"]
    status: Literal["ready", "degraded"]
    detail: str


class ReadinessStatus(ApiModel):
    status: Literal["ready", "degraded"]
    components: list[ReadinessComponent]


class WorkflowNodeSummary(ApiModel):
    runs: int
    errors: int
    error_rate: float
    average_duration_ms: float
    p50_duration_ms: float
    p95_duration_ms: float


class ObservabilitySloAlert(ApiModel):
    node: str
    metric: Literal["p95_duration_ms", "error_rate"]
    observed: float
    threshold: float


class ObservabilitySummary(ApiModel):
    schema_version: Literal["2026-12-17"] = "2026-12-17"
    events: int
    invalid_events: int = 0
    nodes: dict[str, WorkflowNodeSummary] = Field(default_factory=dict)
    slo_alerts: list[ObservabilitySloAlert] = Field(default_factory=list)


class TelemetryQualityIssue(ApiModel):
    code: Literal[
        "incomplete_event_window",
        "missing_metric_samples",
        "invalid_metric_samples",
        "nonmonotonic_timestamps",
    ]
    message: str


class TelemetryQualityReport(ApiModel):
    profile_id: str
    frame_count: int
    event_frame: int
    pre_event_window_s: float
    post_event_window_s: float
    required_pre_event_s: float
    required_post_event_s: float
    missing_metric_samples: dict[str, int] = Field(default_factory=dict)
    invalid_metric_samples: dict[str, int] = Field(default_factory=dict)
    timestamps_monotonic: bool
    triage_eligible: bool
    issues: list[TelemetryQualityIssue] = Field(default_factory=list)


class CustomerTelemetryPacket(RootModel[dict[str, Any]]):
    """Pydantic boundary for a profile-specific customer JSON event packet."""


class TelemetryIngestionResult(ApiModel):
    profile_id: str
    scenario_id: str
    status: Literal["accepted", "rejected_data_quality"]
    stored: bool
    quality: TelemetryQualityReport
