variable "project_name" {
  description = "Lowercase DNS-safe product identifier shared by cloud resources."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,20}$", var.project_name))
    error_message = "project_name must be 3-21 lowercase letters, numbers, or hyphens and start with a letter."
  }
}

variable "environment" {
  description = "Deployment environment label."
  type        = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be dev, staging, or prod."
  }
}

variable "backend_image" {
  description = "Immutable backend container image reference, preferably pinned by digest."
  type        = string

  validation {
    condition     = length(trimspace(var.backend_image)) > 0
    error_message = "backend_image must be a non-empty container image reference."
  }
}

variable "frontend_image" {
  description = "Immutable frontend container image reference, preferably pinned by digest."
  type        = string

  validation {
    condition     = length(trimspace(var.frontend_image)) > 0
    error_message = "frontend_image must be a non-empty container image reference."
  }
}

variable "backend_replicas" {
  description = "Backend replica count. The current local-runtime implementation supports one."
  type        = number
  default     = 1

  validation {
    condition     = var.backend_replicas >= 1 && var.backend_replicas <= 10
    error_message = "backend_replicas must be between 1 and 10."
  }
}

variable "frontend_replicas" {
  description = "Frontend replica count."
  type        = number
  default     = 1

  validation {
    condition     = var.frontend_replicas >= 1 && var.frontend_replicas <= 10
    error_message = "frontend_replicas must be between 1 and 10."
  }
}

variable "graph_backend" {
  description = "Provenance graph backend selected by the FastAPI application."
  type        = string
  default     = "networkx"

  validation {
    condition     = contains(["networkx", "relate"], var.graph_backend)
    error_message = "graph_backend must be networkx or relate."
  }
}

variable "checkpoint_backend" {
  description = "LangGraph checkpoint backend; PostgreSQL setup is an operator-owned release step."
  type        = string
  default     = "sqlite"
  validation {
    condition     = contains(["sqlite", "postgresql"], var.checkpoint_backend)
    error_message = "checkpoint_backend must be sqlite or postgresql."
  }
}

variable "llm_config" {
  description = "Non-secret LLM provider configuration. Credentials must use cloud secret references."
  type = object({
    enabled           = bool
    provider          = string
    model             = string
    base_url          = string
    azure_endpoint    = string
    azure_deployment  = string
    azure_api_version = string
  })
  default = {
    enabled           = false
    provider          = "openai"
    model             = ""
    base_url          = ""
    azure_endpoint    = ""
    azure_deployment  = ""
    azure_api_version = ""
  }
  validation {
    condition     = contains(["openai", "openai_compatible", "azure_openai"], var.llm_config.provider)
    error_message = "llm_config.provider must be openai, openai_compatible, or azure_openai."
  }
  validation {
    condition = !var.llm_config.enabled || (
      var.llm_config.model != "" && (
        (var.llm_config.provider == "openai" && var.llm_config.base_url == "") ||
        (var.llm_config.provider == "openai_compatible" && var.llm_config.base_url != "") ||
        (var.llm_config.provider == "azure_openai" && var.llm_config.base_url == "" &&
          var.llm_config.azure_endpoint != "" && var.llm_config.azure_deployment != "" &&
        var.llm_config.azure_api_version != "")
      )
    )
    error_message = "Enabled LLM requires a model and valid provider-specific endpoint settings."
  }
}

variable "rag_backend" {
  description = "Investigation-guidance retrieval backend."
  type        = string
  default     = "tfidf"

  validation {
    condition     = contains(["tfidf", "qdrant"], var.rag_backend)
    error_message = "rag_backend must be tfidf or qdrant."
  }
}

variable "qdrant_url" {
  description = "Managed Qdrant endpoint used only when rag_backend is qdrant."
  type        = string
  default     = ""
  sensitive   = false
}

variable "auth_mode" {
  description = "Backend authentication mode. disabled is local/demo only; oidc validates bearer tokens."
  type        = string
  default     = "disabled"

  validation {
    condition     = contains(["disabled", "oidc"], var.auth_mode)
    error_message = "auth_mode must be disabled or oidc."
  }
}

variable "auth_issuer" {
  description = "Expected OIDC issuer URL. Public identity metadata, not a secret."
  type        = string
  default     = ""
}

variable "auth_audience" {
  description = "Expected API audience in the bearer token. Public identity metadata."
  type        = string
  default     = ""
}

variable "auth_jwks_url" {
  description = "OIDC JSON Web Key Set endpoint for backend token validation."
  type        = string
  default     = ""
}

variable "auth_roles_claim" {
  description = "JWT claim containing application roles."
  type        = string
  default     = "roles"
}

variable "auth_name_claim" {
  description = "JWT claim used for the human-readable audit identity."
  type        = string
  default     = "name"
}

variable "cors_origins" {
  description = "Trusted browser origins. Empty is valid for a same-origin gateway deployment."
  type        = list(string)
  default     = []
}

variable "tags" {
  description = "Additional cloud-resource tags."
  type        = map(string)
  default     = {}
}
