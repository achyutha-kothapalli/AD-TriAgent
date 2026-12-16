variable "name_prefix" {
  type = string
}

variable "subnet_ids" {
  type = list(string)
}

variable "runtime_security_group_id" {
  type = string
}

variable "tags" {
  type = map(string)
}
