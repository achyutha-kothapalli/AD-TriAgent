import type { Case, Rule, Scenario, ScenarioSummary } from "./types";

// In development Vite proxies /api to FastAPI. In a deployed build, set
// VITE_API_URL when the API is hosted on a different origin.
const API_URL = import.meta.env.VITE_API_URL || "";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export type ReviewAction = "approve" | "request_more_evidence" | "reject";

export const triageApi = {
  listScenarios: () => request<ScenarioSummary[]>("/api/scenarios"),
  getScenario: (scenarioId: string) => request<Scenario>(`/api/scenarios/${scenarioId}`),
  runTriage: (scenarioId: string) => request<Case>(`/api/scenarios/${scenarioId}/triage`, { method: "POST" }),
  addComment: (caseId: string, input: { author: string; role: string; body: string; is_simulated_persona: boolean }) =>
    request<{ case: Case }>(`/api/cases/${caseId}/comments`, { method: "POST", body: JSON.stringify(input) }),
  recordReview: (caseId: string, action: ReviewAction, note: string) =>
    request<Case>(`/api/cases/${caseId}/review`, {
      method: "POST",
      body: JSON.stringify({ reviewer: "Sam Owner", reviewer_role: "System owner", action, note }),
    }),
  testRule: (ruleId: string) => request<Rule>(`/api/rules/${ruleId}/test`, { method: "POST" }),
  approveRule: (ruleId: string) =>
    request<Rule>(`/api/rules/${ruleId}/approve`, {
      method: "POST",
      body: JSON.stringify({ owner: "Sam Owner", note: "Approved after synthetic regression review." }),
    }),
};
