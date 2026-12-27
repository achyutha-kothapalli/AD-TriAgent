locals {
  name_prefix = "${var.project_name}-${var.environment}"
  common_tags = merge(
    {
      Application = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
      Repository  = "AD-TriAgent"
    },
    var.tags,
  )
  backend_environment = {
    CORS_ORIGINS                    = join(",", var.cors_origins)
    DATA_DIR                        = "data/generated"
    RUNTIME_DIR                     = "data/runtime"
    CHECKPOINT_BACKEND              = var.checkpoint_backend
    TRIAGE_MANAGE_RUNTIME_OWNERSHIP = "false"
    AUTH_MODE                       = var.auth_mode
    AUTH_ISSUER                     = var.auth_issuer
    AUTH_AUDIENCE                   = var.auth_audience
    AUTH_JWKS_URL                   = var.auth_jwks_url
    AUTH_ROLES_CLAIM                = var.auth_roles_claim
    AUTH_NAME_CLAIM                 = var.auth_name_claim
    GRAPH_BACKEND                   = var.graph_backend
    RAG_ENABLED                     = "true"
    RAG_BACKEND                     = var.rag_backend
    RAG_TOP_K                       = "3"
    LLM_ENABLED                     = tostring(var.llm_config.enabled)
    LLM_PROVIDER                    = var.llm_config.provider
    LLM_MODEL                       = var.llm_config.model
    LLM_BASE_URL                    = var.llm_config.base_url
    AZURE_OPENAI_ENDPOINT           = var.llm_config.azure_endpoint
    AZURE_OPENAI_DEPLOYMENT         = var.llm_config.azure_deployment
    AZURE_OPENAI_API_VERSION        = var.llm_config.azure_api_version
    MLFLOW_ENABLED                  = "false"
    MLFLOW_LANGCHAIN_AUTOLOG        = "false"
    OBSERVABILITY_STDOUT_ENABLED    = "true"
  }
}

resource "terraform_data" "current_runtime_guardrails" {
  input = {
    backend_replicas = var.backend_replicas
    graph_backend    = var.graph_backend
  }

  lifecycle {
    precondition {
      condition     = var.backend_replicas == 1
      error_message = "The workflow and embedded graph require exactly one backend replica; PostgreSQL case storage alone does not remove this limit."
    }

    precondition {
      condition     = var.environment != "prod" || var.auth_mode == "oidc"
      error_message = "Production reference deployments require AUTH_MODE=oidc. Do not expose the local disabled-auth demo publicly."
    }

    precondition {
      condition     = var.auth_mode != "oidc" || (var.auth_issuer != "" && var.auth_audience != "" && var.auth_jwks_url != "")
      error_message = "OIDC deployments require auth_issuer, auth_audience, and auth_jwks_url."
    }

    precondition {
      condition     = !(var.graph_backend == "relate" && var.backend_replicas > 1)
      error_message = "RelateDB is embedded and single-writer. GRAPH_BACKEND=relate requires exactly one backend replica."
    }

    precondition {
      condition     = var.rag_backend != "qdrant" || var.qdrant_url != ""
      error_message = "RAG_BACKEND=qdrant requires a managed QDRANT_URL; this reference stack does not deploy a Qdrant cluster."
    }
  }
}
