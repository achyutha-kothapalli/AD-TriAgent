variable "name_prefix" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "subnet_ids" {
  type = list(string)
}

variable "load_balancer_security_group_id" {
  type = string
}

variable "backend_security_group_id" {
  type = string
}

variable "frontend_security_group_id" {
  type = string
}

variable "runtime_file_system_id" {
  type = string
}

variable "runtime_access_point_id" {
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

variable "backend_secret_arns" {
  type    = map(string)
  default = {}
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
