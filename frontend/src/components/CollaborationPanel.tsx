import type { FormEvent } from "react";

import type { Case, Rule } from "../types";

function RuleCard({ rule, onTest, onApprove }: { rule: Rule; onTest: (id: string) => void; onApprove: (id: string) => void }) {
  return <article className="rule-card"><div className="rule-meta"><span className={`status ${rule.status}`}>{rule.status}</span><code>{rule.id}</code></div><p>{rule.definition}</p>{rule.test && <p className="test-result">Regression: {rule.test.precision * 100}% precision · {rule.test.recall * 100}% recall · {rule.test.support} supporting cases</p>}<div className="rule-actions">{rule.status === "candidate" && <button className="secondary" onClick={() => onTest(rule.id)}>Run regression</button>}{rule.status === "tested" && rule.test?.passed && <button className="primary small" onClick={() => onApprove(rule.id)}>Approve as owner</button>}{rule.status === "tested" && !rule.test?.passed && <span className="muted">Needs refinement before approval</span>}{rule.status === "active" && <span className="approved">Approved by {rule.approved_by}</span>}</div></article>;
}

type ReviewAction = "approve" | "request_more_evidence" | "reject";

export function CollaborationPanel({ caseRecord, comment, role, simulated, onCommentChange, onRoleChange, onSimulatedChange, onSubmitComment, onReview, onTestRule, onApproveRule }: {
  caseRecord: Case;
  comment: string;
  role: string;
  simulated: boolean;
  onCommentChange: (value: string) => void;
  onRoleChange: (value: string) => void;
  onSimulatedChange: (value: boolean) => void;
  onSubmitComment: (event: FormEvent) => void;
  onReview: (action: ReviewAction) => void;
  onTestRule: (ruleId: string) => void;
  onApproveRule: (ruleId: string) => void;
}) {
  const review = caseRecord.human_review;
  return <aside className="right-column"><section className="collaboration panel"><p className="eyebrow">Shared workspace</p><h2>Expert collaboration</h2><div className="review-gate"><strong>{review?.status === "pending" ? "Human review required" : "Review recorded"}</strong><span>{review?.reviewers.join(" → ")}</span><small>{review?.decision_boundary}</small>{review?.status === "pending" ? <div className="review-actions"><button className="primary small" onClick={() => onReview("approve")}>Approve triage</button><button className="secondary small" onClick={() => onReview("request_more_evidence")}>Request evidence</button><button className="secondary small" onClick={() => onReview("reject")}>Reject route</button></div> : <small>{review?.reviewed_by}: {review?.note}</small>}</div><div className="activity-list">{caseRecord.activity.slice().reverse().slice(0, 5).map((activity) => <div className="activity" key={activity.id}><strong>{activity.actor}</strong><span>{activity.message}</span></div>)}</div><form onSubmit={onSubmitComment}><textarea value={comment} onChange={(event) => onCommentChange(event.target.value)} placeholder="Add evidence, dissent, or a proposed triage refinement…" /><div className="form-row"><select value={role} onChange={(event) => onRoleChange(event.target.value)}><option>Safety reviewer</option><option>Perception and localization expert</option><option>Prediction and behavior expert</option><option>Planning and controls expert</option><option>System health and ODD expert</option></select><label><input type="checkbox" checked={simulated} onChange={(event) => onSimulatedChange(event.target.checked)} /> Persona</label></div><button className="primary small" type="submit">Submit to case</button></form></section><section className="rules panel"><p className="eyebrow">Knowledge graph</p><h2>Rule lifecycle</h2>{caseRecord.rules.length === 0 ? <p className="muted">Expert input will create a candidate rule with full provenance.</p> : caseRecord.rules.map((rule) => <RuleCard key={rule.id} rule={rule} onTest={onTestRule} onApprove={onApproveRule} />)}</section></aside>;
}
