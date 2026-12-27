from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ASYMMETRIC_JWT_ALGORITHMS = {"RS256", "RS384", "RS512", "ES256", "ES384", "ES512"}


class Settings(BaseSettings):
    """Application configuration. Secrets are loaded only on the server."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    cors_origins: str = "http://localhost:5173"
    data_dir: str = "data/generated"
    runtime_dir: str = "data/runtime"
    customer_profile_dir: str = "customer_profiles"
    ingested_scenario_dir: str = "data/runtime/ingested_scenarios"
    case_store_backend: Literal["json", "postgresql"] = "json"
    database_url: str | None = None
    checkpoint_backend: Literal["sqlite", "postgresql"] = "sqlite"
    checkpoint_database_url: str | None = None
    auth_mode: Literal["disabled", "oidc"] = "disabled"
    auth_issuer: str | None = None
    auth_audience: str | None = None
    auth_jwks_url: str | None = None
    auth_roles_claim: str = "roles"
    auth_name_claim: str = "name"
    auth_jwt_algorithms: str = "RS256,ES256"
    graph_backend: Literal["networkx", "relate"] = "networkx"
    relate_graph_path: str = "data/runtime/relate_graph"
    llm_provider: Literal["openai", "openai_compatible", "azure_openai"] | None = None
    llm_api_key: str | None = None
    llm_model: str = ""
    llm_base_url: str | None = None
    azure_openai_endpoint: str | None = None
    azure_openai_deployment: str | None = None
    azure_openai_api_version: str | None = None
    llm_enabled: bool = True
    llm_timeout_seconds: float = Field(default=12.0, gt=0, le=120)
    llm_max_attempts: int = Field(default=2, ge=1, le=5)
    outbound_retry_base_delay_ms: int = Field(default=200, ge=0, le=10_000)
    rag_enabled: bool = True
    rag_top_k: int = 3
    rag_corpus_path: str = "backend/app/knowledge/documents/manifest.json"
    rag_backend: str = "tfidf"
    rag_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "triage_guidance"
    qdrant_local_path: str = "data/runtime/qdrant"
    qdrant_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str | None = None
    mlflow_experiment: str = "AD-TriAgent"
    mlflow_langchain_autolog: bool = False
    observability_p95_latency_slo_ms: float = Field(default=2000.0, gt=0)
    observability_error_rate_slo: float = Field(default=0.05, ge=0, le=1)
    observability_stdout_enabled: bool = False
    slack_webhook_url: str | None = None
    slack_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    slack_max_attempts: int = Field(default=2, ge=1, le=5)

    @model_validator(mode="after")
    def require_oidc_configuration(self) -> Settings:
        if self.checkpoint_backend == "postgresql" and (
            not self.checkpoint_database_url
            or not self.checkpoint_database_url.startswith(("postgresql://", "postgresql+psycopg://"))
        ):
            raise ValueError("CHECKPOINT_DATABASE_URL must be a PostgreSQL connection URL")
        # Preserve existing OpenAI-compatible deployments that predate
        # LLM_PROVIDER and configured only LLM_BASE_URL.
        if self.llm_provider is None:
            self.llm_provider = "openai_compatible" if self.llm_base_url else "openai"
        if self.auth_mode == "oidc" and not all(
            [self.auth_issuer, self.auth_audience, self.auth_jwks_url]
        ):
            raise ValueError(
                "AUTH_ISSUER, AUTH_AUDIENCE, and AUTH_JWKS_URL are required when AUTH_MODE=oidc"
            )
        algorithms = {
            algorithm.strip() for algorithm in self.auth_jwt_algorithms.split(",") if algorithm.strip()
        }
        if self.auth_mode == "oidc" and (
            not algorithms or not algorithms.issubset(ASYMMETRIC_JWT_ALGORITHMS)
        ):
            raise ValueError(
                "AUTH_JWT_ALGORITHMS must contain only supported asymmetric RS* or ES* algorithms"
            )
        if self.llm_api_key and self.llm_provider == "openai_compatible" and not self.llm_base_url:
            raise ValueError("LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible")
        if self.llm_api_key and self.llm_provider == "openai" and self.llm_base_url:
            raise ValueError("LLM_BASE_URL must be empty when LLM_PROVIDER=openai")
        if self.llm_api_key and self.llm_provider == "azure_openai":
            required_azure_settings = {
                "AZURE_OPENAI_ENDPOINT": self.azure_openai_endpoint,
                "AZURE_OPENAI_DEPLOYMENT": self.azure_openai_deployment,
                "AZURE_OPENAI_API_VERSION": self.azure_openai_api_version,
            }
            missing = [name for name, value in required_azure_settings.items() if not value]
            if missing:
                raise ValueError(
                    f"{', '.join(missing)} are required when LLM_PROVIDER=azure_openai and LLM_API_KEY is set"
                )
            if self.llm_base_url:
                raise ValueError("LLM_BASE_URL must be empty when LLM_PROVIDER=azure_openai")
        return self

    @property
    def scenario_path(self) -> Path:
        return self._path_from_root(self.data_dir)

    @property
    def runtime_path(self) -> Path:
        return self._path_from_root(self.runtime_dir)

    @property
    def customer_profile_path(self) -> Path:
        return self._path_from_root(self.customer_profile_dir)

    @property
    def ingested_scenario_path(self) -> Path:
        return self._path_from_root(self.ingested_scenario_dir)

    @property
    def rag_corpus_file(self) -> Path:
        return self._path_from_root(self.rag_corpus_path)

    @property
    def qdrant_local_directory(self) -> Path:
        return self._path_from_root(self.qdrant_local_path)

    @property
    def relate_graph_directory(self) -> Path:
        return self._path_from_root(self.relate_graph_path)

    @property
    def mlflow_local_database(self) -> Path:
        """SQLite database used by the supported local MLflow tracking store."""

        return self.runtime_path / "mlflow.db"

    @property
    def mlflow_local_tracking_uri(self) -> str:
        return f"sqlite:///{self.mlflow_local_database.as_posix()}"

    def _path_from_root(self, configured_path: str) -> Path:
        path = Path(configured_path)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
