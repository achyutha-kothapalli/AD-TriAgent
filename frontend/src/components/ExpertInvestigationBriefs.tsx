import type { ExpertInvestigationBrief } from "../types";

export function ExpertInvestigationBriefs({ briefs }: { briefs: ExpertInvestigationBrief[] }) {
  if (briefs.length === 0) return null;

  return <section className="expert-briefs" aria-label="Agent-prepared expert investigation briefs">
    <div className="expert-briefs-heading"><div><p className="eyebrow">Shared investigation context</p><h3>Agent-prepared expert briefs</h3></div><span>Advisory only</span></div>
    <p className="expert-briefs-boundary">Each bounded specialist sees the same deterministic evidence and approved retrieval references. Human reviewers retain all routing, root-cause, and rule decisions.</p>
    <div className="expert-brief-list">{briefs.map((brief) => <article className="expert-brief" key={brief.agent_id}>
      <div className="expert-brief-meta"><strong>{brief.role}</strong><span>{brief.selection_basis === "primary_family" ? "Primary route" : "Contributing factor"}</span></div>
      <p>{brief.objective}</p>
      {brief.evidence_focus.length > 0 && <p className="expert-evidence"><strong>Evidence focus:</strong> {brief.evidence_focus.map((item) => `${item.metric} ${item.value}${item.unit}`).join(" · ")}</p>}
      <ul>{brief.investigation_questions.map((question) => <li key={question}>{question}</li>)}</ul>
      <small>{brief.source_ids.length > 0 ? `Approved retrieval references: ${brief.source_ids.join(", ")}` : "No retrieval reference was available; use telemetry evidence and human review."}</small>
    </article>)}</div>
  </section>;
}
