variable "aws_region" {
  description = "AWS region for this independently managed deployment."
  type        = string
  default     = "eu-central-1"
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
  description = "Backend image from ECR or another accessible registry, pinned by digest for production."
  type        = string
}

variable "frontend_image" {
  description = "Frontend image from ECR or another accessible registry, built with an empty VITE_API_URL for same-origin routing."
  type        = string
}

variable "vpc_cidr" {
  type    = string
  default = "10.42.0.0/16"
}

variable "allowed_ingress_cidrs" {
  description = "CIDRs allowed to reach the public HTTP load balancer. Restrict this before a non-demo deployment."
  type        = list(string)
  default     = ["0.0.0.0/0"]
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
  type    = list(string)
  default = []
}

variable "tags" {
  type    = map(string)
  default = {}
}

variable "backend_secret_arns" {
  description = "Allow-listed backend environment names mapped to Secrets Manager ARNs; never secret values."
  type        = map(string)
  default     = {}
  validation {
    condition = alltrue([
      for name, arn in var.backend_secret_arns :
      contains(["LLM_API_KEY", "QDRANT_API_KEY", "DATABASE_URL", "CHECKPOINT_DATABASE_URL", "SLACK_WEBHOOK_URL"], name) &&
      can(regex("^arn:[a-z0-9-]+:secretsmanager:[a-z0-9-]+:[0-9]{12}:secret:[a-zA-Z0-9/_+=.@-]+$", arn))
    ])
    error_message = "Only approved environment names and Secrets Manager secret ARNs are permitted."
  }
}
