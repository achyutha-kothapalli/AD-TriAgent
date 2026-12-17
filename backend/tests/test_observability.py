import json

from app.services.observability import WorkflowObserver


def test_observer_summarizes_latency_error_rate_and_slo_alerts(tmp_path) -> None:
    path = tmp_path / "workflow_events.jsonl"
    observer = WorkflowObserver(path, p95_latency_slo_ms=100, error_rate_slo=0.2)

    observer.record(
        scenario_id="scenario-1",
        node="draft_explanation",
        outcome="ok",
        duration_ms=30,
        details={
            "narrative_source": "fallback",
            "guidance_degradation_reason": "OSError",
            "raw_telemetry": {"speed": 12},
        },
    )
    observer.record(
        scenario_id="scenario-2",
        node="draft_explanation",
        outcome="ok",
        duration_ms=50,
        details={"narrative_source": "llm"},
    )
    observer.record(
        scenario_id="scenario-3",
        node="draft_explanation",
        outcome="error",
        duration_ms=150,
        details={"error_type": "TimeoutError"},
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write("partial event\n")

    summary = observer.summary()
    event = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    node = summary.nodes["draft_explanation"]

    assert event["details"] == {
        "narrative_source": "fallback",
        "guidance_degradation_reason": "OSError",
    }
    assert summary.events == 3
    assert summary.invalid_events == 1
    assert node.runs == 3
    assert node.errors == 1
    assert node.error_rate == 0.3333
    assert node.average_duration_ms == 76.67
    assert node.p50_duration_ms == 50
    assert node.p95_duration_ms == 150
    assert {(alert.metric, alert.observed) for alert in summary.slo_alerts} == {
        ("p95_duration_ms", 150),
        ("error_rate", 0.3333),
    }


def test_observer_returns_empty_summary_when_no_events_exist(tmp_path) -> None:
    summary = WorkflowObserver(tmp_path / "missing.jsonl").summary()

    assert summary.events == 0
    assert summary.invalid_events == 0
    assert summary.nodes == {}
    assert summary.slo_alerts == []
