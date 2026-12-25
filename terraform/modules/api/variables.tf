variable "name" {
  type = string
}

variable "region" {
  type = string
}

variable "queue_name" {
  type = string
}

variable "queue_arn" {
  type = string
}

variable "request_schema" {
  type = string
}

variable "rate_limit" {
  type = number
}

variable "burst_limit" {
  type = number
}

variable "manage_account_logging" {
  type = bool
}
