variable "name" {
  description = "Prefix for every resource"
  type        = string
  default     = "event-driven-notifications"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,29}$", var.name))
    error_message = "Use 3 to 30 lowercase letters, digits or hyphens, starting with a letter."
  }
}

variable "region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "kubernetes_version" {
  description = "EKS version, which must be one that the KEDA release in scripts/deploy.sh is tested against"
  type        = string
  default     = "1.36"
}

variable "cluster_public_access_cidrs" {
  description = "CIDR blocks allowed to reach the Kubernetes API endpoint"
  type        = list(string)
}

variable "visibility_timeout_seconds" {
  description = "How long a received message stays hidden from other workers"
  type        = number
  default     = 60

  validation {
    condition     = var.visibility_timeout_seconds >= 60 && var.visibility_timeout_seconds <= 43200
    error_message = "Use a value between 60 and 43200."
  }
}

variable "max_receive_count" {
  description = "Delivery attempts before SQS moves a message to the DLQ"
  type        = number
  default     = 5
}

variable "delivery_mode" {
  description = "log writes notifications to the worker log, aws sends them through SES and SNS"
  type        = string
  default     = "log"

  validation {
    condition     = contains(["log", "aws"], var.delivery_mode)
    error_message = "Use log or aws."
  }
}

variable "ses_sender" {
  description = "Verified SES address used as the sender when delivery_mode is aws"
  type        = string
  default     = ""

  validation {
    condition     = var.delivery_mode == "log" || var.ses_sender != ""
    error_message = "ses_sender is required when delivery_mode is aws."
  }
}

variable "api_rate_limit" {
  description = "Steady requests per second allowed for the API key"
  type        = number
  default     = 50
}

variable "api_burst_limit" {
  description = "Burst size allowed for the API key"
  type        = number
  default     = 100
}

variable "manage_api_gateway_account" {
  description = "Set the account-wide API Gateway logging role, disable if the account already has one"
  type        = bool
  default     = true
}

variable "alarm_email" {
  description = "Address that receives CloudWatch alarms, leave empty to skip the subscription"
  type        = string
  default     = ""
}
