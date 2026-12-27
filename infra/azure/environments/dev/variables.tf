variable "location" {
  description = "Azure region for this independently managed deployment."
  type        = string
  default     = "westeurope"
}
variable "project_name" {
  type    = string
  default = "ad-triagent"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "backend_image" {
  description = "Backend image from ACR or another accessible registry, pinned by digest for production."
  type        = string
}

variable "frontend_image" {
  description = "Frontend image from ACR or another accessible registry. It must be built with the backend Container App URL as VITE_API_URL."
  type        = string
}

variable "backend_replicas" {
  type    = number
  default = 1
}

variable "frontend_replicas" {
  type    = number
  default = 1
}

variable "graph_backend" {
  type    = string
  default = "networkx"
}

variable "checkpoint_backend" {
  type    = string
  default = "sqlite"
}

variable "llm_config" {
  description = "Non-secret LLM settings; leave disabled for the no-key demo."
  type = object({
    enabled           = bool
    provider          = string
    model             = string
    base_url          = string
    azure_endpoint    = string
    azure_deployment  = string
    azure_api_version = string
  })
  default = { enabled = false, provider = "openai", model = "", base_url = "", azure_endpoint = "", azure_deployment = "", azure_api_version = "" }
}

variable "rag_backend" {
  type    = string
  default = "tfidf"
}

variable "qdrant_url" {
  type      = string
  default   = ""
  sensitive = true
}

variable "auth_mode" {
  type    = string
  default = "disabled"
}

variable "auth_issuer" {
  type    = string
  default = ""
}

variable "auth_audience" {
  type    = string
  default = ""
}

variable "auth_jwks_url" {
  type    = string
  default = ""
}

variable "auth_roles_claim" {
  type    = string
  default = "roles"
}

variable "auth_name_claim" {
  type    = string
  default = "name"
}

variable "cors_origins" {
  description = "Set to the deployed frontend origin before serving browser traffic."
  type        = list(string)
  default     = []
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "key_vault_id" {
  description = "Existing RBAC-enabled Key Vault resource ID. No secret values belong in Terraform."
  type        = string
  default     = ""
}

variable "backend_secret_uris" {
  description = "Allowed backend environment names mapped to Key Vault secret URIs."
  type        = map(string)
  default     = {}
  validation {
    condition = alltrue([
      for name, uri in var.backend_secret_uris :
      contains(["LLM_API_KEY", "QDRANT_API_KEY", "DATABASE_URL", "CHECKPOINT_DATABASE_URL", "SLACK_WEBHOOK_URL"], name) &&
      can(regex("^https://[a-zA-Z0-9-]+\\.vault\\.azure\\.net/secrets/[a-zA-Z0-9-]+(/[^/]+)?$", uri))
    ])
    error_message = "Only approved environment names and Key Vault secret URIs are permitted."
  }
}
