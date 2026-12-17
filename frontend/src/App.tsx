import { type FormEvent, useEffect, useRef, useState } from "react";

import { setAccessToken, type ReviewAction, triageApi } from "./api";
import { endSession, startSession, type BrowserSession } from "./auth";
import { CaseQueue } from "./components/CaseQueue";
import { CollaborationPanel } from "./components/CollaborationPanel";
import { ScenarioReplay } from "./components/ScenarioReplay";
import { ScenarioMetrics, TriageResult } from "./components/TriageResult";
import type { Case, Principal, Rule, Scenario, ScenarioSummary } from "./types";

function initialFrame(scenario: Scenario) {
  return Math.max(0, scenario.event_frame - 20);
}

function reviewNote(action: ReviewAction) {
  return {
    approve: "Evidence packet is sufficient for follow-up.",
    request_more_evidence: "Please add supporting telemetry or an expert assessment.",
    reject: "The preliminary routing needs reassessment by the triage team.",
  }[action];
}

function App() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [caseRecord, setCaseRecord] = useState<Case | null>(null);
  const [frameIndex, setFrameIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [role, setRole] = useState("Safety reviewer");
  const [simulated, setSimulated] = useState(false);
  const [session, setSession] = useState<BrowserSession | null>(null);
  const [principal, setPrincipal] = useState<Principal | null>(null);
  const authStarted = useRef(false);

  useEffect(() => {
    if (authStarted.current) return;
    authStarted.current = true;
    async function authenticate() {
      try {
        const activeSession = await startSession();
        if (activeSession.state === "authenticated") {
          setAccessToken(activeSession.accessToken);
          setPrincipal(await triageApi.me());
        }
        setSession(activeSession);
      } catch (reason) {
        setError((reason as Error).message);
        setSession({ state: "disabled" });
        setLoading(false);
      }
    }
    void authenticate();
  }, []);

  useEffect(() => {
    if (!session || session.state === "redirecting") return;
    let cancelled = false;
    async function loadInitialScenario() {
      setLoading(true);
      try {
        const items = await triageApi.listScenarios();
        if (cancelled) return;
        setScenarios(items);
        if (!items[0]) return;
        const selected = await triageApi.getScenario(items[0].id);
        if (cancelled) return;
        setScenario(selected);
        setCaseRecord(null);
        setFrameIndex(initialFrame(selected));
        setError(null);
      } catch (reason) {
        if (!cancelled) setError((reason as Error).message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void loadInitialScenario();
    return () => { cancelled = true; };
  }, [session]);

  useEffect(() => {
    if (!playing || !scenario) return;
    const timer = window.setInterval(() => setFrameIndex((current) => (current + 1) % scenario.frames.length), 110);
    return () => window.clearInterval(timer);
  }, [playing, scenario]);

  async function selectScenario(id: string) {
    try {
      setLoading(true);
      const selected = await triageApi.getScenario(id);
      setScenario(selected);
      setCaseRecord(null);
      setFrameIndex(initialFrame(selected));
      setError(null);
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function runTriage() {
    if (!scenario) return;
    try {
      setLoading(true);
      setCaseRecord(await triageApi.runTriage(scenario.id));
      setError(null);
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function submitComment(event: FormEvent) {
    event.preventDefault();
    if (!caseRecord || !comment.trim()) return;
    try {
      const result = await triageApi.addComment(caseRecord.id, {
        author: simulated ? "Simulated expert" : "Human expert",
        role,
        body: comment,
        is_simulated_persona: simulated,
      });
      setCaseRecord(result.case);
      setComment("");
    } catch (reason) {
      setError((reason as Error).message);
    }
  }

  async function testRule(id: string) {
    try {
      const updated = await triageApi.testRule(id);
      setCaseRecord((current) => current ? { ...current, rules: current.rules.map((rule) => rule.id === id ? updated : rule) } : current);
    } catch (reason) { setError((reason as Error).message); }
  }

  async function approveRule(id: string) {
    try {
      const updated = await triageApi.approveRule(id);
      setCaseRecord((current) => current ? { ...current, rules: current.rules.map((rule) => rule.id === id ? updated : rule) } : current);
    } catch (reason) { setError((reason as Error).message); }
  }

  async function recordReview(action: ReviewAction) {
    if (!caseRecord) return;
    try {
      setCaseRecord(await triageApi.recordReview(caseRecord.id, action, reviewNote(action)));
    } catch (reason) { setError((reason as Error).message); }
  }

  async function signOut() {
    await endSession();
  }

  return (
    <main className="app-shell">
      <header className="app-header"><div><p className="eyebrow">Agentic safety workflow · POC</p><h1>Disengagement Triage Room</h1></div><div className="header-status"><span className="dot" /> {scenarios.length || "No"} MetaDrive cases loaded {principal && <><span>·</span><span>{principal.display_name}</span>{session?.state === "authenticated" && <button className="secondary small" onClick={() => void signOut()}>Sign out</button>}</>}</div></header>
      {error && <div className="error-banner">{error}</div>}
      {session?.state === "redirecting" && <section className="empty panel"><h2>Redirecting to sign in</h2><p>Complete authentication with your organisation identity provider.</p></section>}
      {session && session.state !== "redirecting" && !loading && scenarios.length === 0 && <section className="empty panel"><h2>Generate the MetaDrive corpus</h2><p>Run <code>python -m app.scenarios.generate --count 30 --output ../data/generated</code> from <code>backend</code>, then refresh this page.</p></section>}
      {session && session.state !== "redirecting" && scenarios.length > 0 && <div className="workspace">
        <CaseQueue scenarios={scenarios} selectedId={scenario?.id} onSelect={selectScenario} />
        <section className="center-column">
          {scenario && <><div className="case-title"><div><p className="eyebrow">{scenario.id} · {scenario.metadata.map_pattern as string}</p><h2>{scenario.title}</h2></div><div className="play-controls"><button className="secondary" onClick={() => setPlaying((value) => !value)}>{playing ? "Pause" : "Play"}</button><button className="primary" onClick={runTriage} disabled={loading}>{caseRecord ? "Re-run triage" : "Run triage"}</button></div></div><ScenarioReplay scenario={scenario} frameIndex={frameIndex} onFrameChange={setFrameIndex} /><ScenarioMetrics scenario={scenario} frameIndex={frameIndex} /></>}
          {caseRecord && <TriageResult caseRecord={caseRecord} />}
        </section>
        {caseRecord && <CollaborationPanel caseRecord={caseRecord} comment={comment} role={role} simulated={simulated} onCommentChange={setComment} onRoleChange={setRole} onSimulatedChange={setSimulated} onSubmitComment={submitComment} onReview={recordReview} onTestRule={testRule} onApproveRule={approveRule} />}
      </div>}
    </main>
  );
}

export default App;
