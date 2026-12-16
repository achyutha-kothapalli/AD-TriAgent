variable "name_prefix" {
  type = string
}

variable "vpc_cidr" {
  type = string
}

variable "availability_zones" {
  type = list(string)

  validation {
    condition     = length(var.availability_zones) == 2
    error_message = "The AWS reference stack requires exactly two availability zones."
  }
}

variable "allowed_ingress_cidrs" {
  type = list(string)
}

variable "tags" {
  type = map(string)
}
