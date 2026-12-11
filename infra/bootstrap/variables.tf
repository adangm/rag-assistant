variable "budget_email" {
  description = "Email address for monthly AWS account budget notifications."
  type        = string
  nullable    = false

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_email))
    error_message = "budget_email must be a valid email address."
  }
}

variable "budget_limit_usd" {
  description = "Monthly AWS account cost budget in USD."
  type        = number
  default     = 50
  nullable    = false

  validation {
    condition     = var.budget_limit_usd > 0
    error_message = "budget_limit_usd must be greater than zero."
  }
}
