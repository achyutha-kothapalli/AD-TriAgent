variable "name_prefix" {
  type = string
}

variable "location" {
  type = string
}

variable "resource_group_name" {
  type = string
}

variable "container_app_environment_id" {
  type = string
}

variable "container_registry_login_server" {
  type = string
}

variable "workload_identity_id" {
  type = string
}

variable "backend_secrets_identity_id" {
  type    = string
  default = null
}

variable "backend_secret_uris" {
  description = "Allow-listed environment variable names mapped to Key Vault secret URIs; never secret values."
  type        = map(string)
  default     = {}
}

variable "runtime_storage_name" {
  type = string
}

variable "backend_image" {
  type = string
}

variable "frontend_image" {
  type = string
}

variable "backend_environment" {
  type = map(string)
}

variable "backend_replicas" {
  type = number
}

variable "frontend_replicas" {
  type = number
}

variable "tags" {
  type = map(string)
}
