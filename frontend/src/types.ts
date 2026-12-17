export type ScenarioSummary = {
  id: string;
  title: string;
  source: string;
  event_frame: number;
  metadata: Record<string, unknown>;
};

export type Principal = {
  subject: string;
  display_name: string;
  roles: string[];
  auth_mode: "disabled" | "oidc";
};

export type Vehicle = {
  id: string;
  kind: string;
  x: number;
  y: number;
  heading: number;
  speed_mps: number;
  color: string;
};

export type ReplayFrame = {
  index: number;
  timestamp_s: number;
  ego: Vehicle;
  actors: Vehicle[];
  metrics: Record<string, number>;
  alerts: string[];
};

export type RoadLane = {
  id: string;
  polygon: Array<[number, number]>;
  centerline: Array<[number, number]>;
  width_m: number;
};

export type Scenario = ScenarioSummary & {
  sampling_hz: number;
  frames: ReplayFrame[];
  road_geometry: RoadLane[];
};

export type Evidence = { metric: string; value: number; unit: string };

export type InvestigationSource = {
  id: string;
  title: string;
  publisher: string;
  url: string;
  summary: string;
  reuse_basis: string;
  limitations: string;
  relevance_score: number;
};

export type InvestigationGuidance = {
  status: "available" | "disabled" | "no_match" | "unavailable";
  retrieval_method: string;
  decision_boundary: string;
  degraded?: boolean;
  degradation_reason?: string | null;
  directions: Array<{ text: string; source_id: string; passage_id?: string }>;
  sources: InvestigationSource[];
  retrieved_passages?: Array<{
    id: string;
    document_id: string;
    heading: string;
    text: string;
    checksum: string;
    relevance_score: number;
  }>;
  corpus_id?: string;
  corpus_version?: string;
};

export type ExpertInvestigationBrief = {
  agent_id: "safety_specialist" | "perception_specialist" | "prediction_specialist" | "planning_specialist" | "odd_handover_specialist";
  role: string;
  family: string;
  selection_basis: "primary_family" | "contributing_factor";
  objective: string;
  evidence_focus: Evidence[];
  investigation_questions: string[];
  source_ids: string[];
  decision_boundary: string;
};

export type Triage = {
  primary_family: string;
  primary_family_label: string;
  severity: string;
  confidence: number;
  evidence: Evidence[];
  contributing_factors: string[];
  narrative: string;
  narrative_provenance?: {
    source: string;
    model?: string | null;
    provider?: "openai" | "openai_compatible" | "azure_openai" | null;
    fallback_reason?: string | null;
  };
  active_rules: Rule[];
  investigation_guidance?: InvestigationGuidance;
  expert_briefs: ExpertInvestigationBrief[];
};

export type Rule = {
  id: string;
  version: number;
  status: "candidate" | "tested" | "active" | "rejected";
  family: string;
  definition: string;
  test?: { precision: number; recall: number; support: number; passed: boolean };
  approved_by?: string;
};

export type Activity = { id: string; at: string; kind: string; actor: string; message: string };

export type Case = {
  id: string;
  scenario_id: string;
  scenario_title: string;
  status: string;
  triage: Triage;
  comments: Array<{ id: string; author: string; role: string; body: string; at: string; is_simulated_persona: boolean }>;
  rules: Rule[];
  activity: Activity[];
  workflow?: { engine: string; state: string; review_route: string[] };
  human_review?: {
    status: string;
    required: boolean;
    reviewers: string[];
    decision_boundary: string;
    reviewed_by?: string;
    reviewed_role?: string;
    note?: string;
  };
};
