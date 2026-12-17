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
