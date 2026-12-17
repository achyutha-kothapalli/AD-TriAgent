import type { Case, Scenario } from "../types";

import { ExpertInvestigationBriefs } from "./ExpertInvestigationBriefs";
import { InvestigationGuidanceCard } from "./InvestigationGuidanceCard";

function Metric({ label, value }: { label: string; value: string }) {
  return <div><span>{label}</span><strong>{value}</strong></div>;
}

export function ScenarioMetrics({ scenario, frameIndex }: { scenario: Scenario; frameIndex: number }) {
  const metrics = scenario.frames[frameIndex]?.metrics ?? {};
  return <section className="metrics-strip panel"><Metric label="TTC" value={`${(metrics.ttc_s ?? 0).toFixed(1)}s`} /><Metric label="Perception" value={`${Math.round((metrics.perception_confidence ?? 0) * 100)}%`} /><Metric label="Lane dev." value={`${(metrics.lane_deviation_m ?? 0).toFixed(1)}m`} /><Metric label="System risk" value={`${Math.round((metrics.system_health_risk ?? 0) * 100)}%`} /></section>;
}

export function TriageResult({ caseRecord }: { caseRecord: Case }) {
  const triage = caseRecord.triage;
  const provenance = triage.narrative_provenance;
  const explanation = provenance?.source.startsWith("llm")
    ? `LLM${provenance.provider ? ` · ${provenance.provider}` : ""}${provenance.model ? ` · ${provenance.model}` : ""}`
    : "deterministic fallback";
  return <section className="triage-result panel"><div className="panel-heading"><div><p className="eyebrow">AI recommendation — requires review</p><h2>{triage.primary_family_label}</h2></div><span className={`severity ${triage.severity.toLowerCase()}`}>{triage.severity}</span></div><div className="provenance-strip"><span>Route: deterministic telemetry</span><span>Explanation: {explanation}</span><span>Workflow: {caseRecord.workflow?.engine ?? "LangGraph"}</span></div><p className="narrative">{triage.narrative}</p><div className="evidence-grid">{triage.evidence.map((item) => <div className="evidence" key={item.metric}><span>{item.metric}</span><strong>{item.value}<small>{item.unit}</small></strong></div>)}</div>{triage.contributing_factors.length > 0 && <p className="contributing">Contributing: {triage.contributing_factors.join(" · ")}</p>}<ExpertInvestigationBriefs briefs={triage.expert_briefs ?? []} />{triage.investigation_guidance && <InvestigationGuidanceCard guidance={triage.investigation_guidance} />}</section>;
}
