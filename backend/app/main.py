"""FastAPI composition root.

Route modules own HTTP behavior; this module only builds lifespan-owned services
and installs the API routers. Keeping composition here makes each feature module
testable without needing to understand the whole application startup sequence.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.api import audit, auth, cases, health, ingestion, rules, scenarios
from app.collaboration.dispatcher import SlackNotifier
from app.config import get_settings
from app.graph.factory import create_knowledge_graph
from app.scenarios.repository import ScenarioRepository
from app.services.audit_factory import create_audit_repository
from app.services.authorization import Authorizer
from app.services.case_store_factory import create_case_store
from app.services.evidence import EvidenceExtractor
from app.services.mlflow_tracing import MLflowTracer
from app.services.narrator import TriageNarrator
from app.services.observability import WorkflowObserver
from app.services.retrieval import create_investigation_retriever
from app.services.rules import RuleMiner
from app.services.telemetry_ingestion import TelemetryIngestionService
from app.workflows.expert_investigation import ExpertInvestigationGraph
from app.workflows.triage import TriageWorkflow


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.runtime_path.mkdir(parents=True, exist_ok=True)
    checkpoint_path = settings.runtime_path / "langgraph_checkpoints.sqlite"
    async with AsyncSqliteSaver.from_conn_string(str(checkpoint_path)) as checkpointer:
        await checkpointer.setup()
        app.state.scenarios = ScenarioRepository(
            settings.scenario_path,
            writable_directory=settings.ingested_scenario_path,
        )
        app.state.ingestion = TelemetryIngestionService(
            settings.customer_profile_path,
            app.state.scenarios,
        )
        app.state.cases = create_case_store(settings)
        app.state.audit = create_audit_repository(settings)
        app.state.authorizer = Authorizer(settings)
        app.state.graph = create_knowledge_graph(settings)
        app.state.extractor = EvidenceExtractor()
        app.state.rules = RuleMiner(app.state.extractor)
        app.state.narrator = TriageNarrator(settings)
        app.state.retriever = create_investigation_retriever(settings)
        app.state.expert_investigation = ExpertInvestigationGraph()
        app.state.observer = WorkflowObserver(
            settings.runtime_path / "workflow_events.jsonl",
            p95_latency_slo_ms=settings.observability_p95_latency_slo_ms,
            error_rate_slo=settings.observability_error_rate_slo,
            stdout_enabled=settings.observability_stdout_enabled,
        )
        app.state.mlflow_tracer = MLflowTracer(settings)
        app.state.triage_workflow = TriageWorkflow(
            app.state.scenarios,
            app.state.cases,
            app.state.graph,
            app.state.extractor,
            app.state.narrator,
            app.state.retriever,
            app.state.expert_investigation,
            app.state.observer,
            app.state.mlflow_tracer,
            checkpointer,
        )
        app.state.notifications = SlackNotifier(settings)
        try:
            yield
        finally:
            app.state.retriever.close()
            app.state.cases.close()
            app.state.audit.close()


settings = get_settings()
app = FastAPI(title="Autonomous Driving Triage Agent", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_correlation(request: Request, call_next):
    """Expose a correlation ID without trusting a user-supplied value verbatim."""

    from uuid import uuid4

    request.state.request_id = f"req-{uuid4().hex}"
    response = await call_next(request)
    response.headers["X-Request-ID"] = request.state.request_id
    return response

for router in (
    health.router,
    auth.router,
    scenarios.router,
    ingestion.router,
    cases.router,
    rules.router,
    audit.router,
):
    app.include_router(router)
