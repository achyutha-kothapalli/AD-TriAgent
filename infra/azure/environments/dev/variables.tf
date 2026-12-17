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
