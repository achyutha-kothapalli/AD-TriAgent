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
    CORS_ORIGINS             = join(",", var.cors_origins)
    DATA_DIR                 = "data/generated"
    RUNTIME_DIR              = "data/runtime"
    GRAPH_BACKEND            = var.graph_backend
    RAG_ENABLED              = "true"
    RAG_BACKEND              = var.rag_backend
    RAG_TOP_K                = "3"
    LLM_ENABLED              = "false"
    MLFLOW_ENABLED           = "false"
    MLFLOW_LANGCHAIN_AUTOLOG = "false"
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
      error_message = "The current app persists cases and LangGraph checkpoints locally; deploy exactly one backend replica until PostgreSQL persistence is merged."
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
