variable "name_prefix" {
  type = string
}

variable "location" {
  type = string
}

variable "tags" {
  type = map(string)
}

variable "key_vault_id" {
  description = "Resource ID of an existing RBAC-enabled vault; empty disables secret references."
  type        = string
  default     = ""
}
