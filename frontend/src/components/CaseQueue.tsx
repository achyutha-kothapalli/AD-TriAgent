import type { Scenario, ScenarioSummary } from "../types";

export function CaseQueue({ scenarios, selectedId, onSelect }: { scenarios: ScenarioSummary[]; selectedId?: string; onSelect: (id: string) => void }) {
  return <aside className="case-queue panel"><div className="panel-heading"><div><p className="eyebrow">Case queue</p><h2>Disengagements</h2></div></div><div className="queue-list">{scenarios.map((item) => <button key={item.id} className={`queue-item ${selectedId === item.id ? "selected" : ""}`} onClick={() => onSelect(item.id)}><span>{item.id.replace("scenario-", "#")}</span><small>{item.metadata.disengagement_initiator === "user" ? "User takeover" : "System disengagement"}</small></button>)}</div></aside>;
}
