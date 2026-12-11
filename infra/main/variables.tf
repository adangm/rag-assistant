variable "api_domain" {
  description = "API hostname below logosfirst.dev, managed at the external DNS provider."
  type        = string
  nullable    = false

  validation {
    condition = (
      length(var.api_domain) <= 253 &&
      can(regex("^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\\.)+logosfirst\\.dev$", var.api_domain))
    )
    error_message = "api_domain must be a lowercase subdomain of logosfirst.dev without a scheme, path, or trailing dot."
  }
}

variable "image_tag" {
  description = "Tag already pushed to the rag-assistant-api ECR repository."
  type        = string
  default     = "latest"
  nullable    = false

  validation {
    condition     = can(regex("^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$", var.image_tag))
    error_message = "image_tag must be a valid Docker image tag of at most 128 characters."
  }
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class."
  type        = string
  default     = "db.t4g.micro"
  nullable    = false

  validation {
    condition     = can(regex("^db\\.[a-z0-9]+\\.[a-z0-9]+$", var.db_instance_class))
    error_message = "db_instance_class must have the form db.family.size."
  }
}

variable "db_engine_version" {
  description = "PostgreSQL 17 version; major-only lets RDS choose the minor version."
  type        = string
  default     = "17"
  nullable    = false

  validation {
    condition     = can(regex("^17(\\.[0-9]+)?$", var.db_engine_version))
    error_message = "db_engine_version must use PostgreSQL major 17 to match the local database."
  }
}

variable "task_cpu" {
  description = "Fargate CPU units (1024 units = 1 vCPU)."
  type        = number
  default     = 256
  nullable    = false

  validation {
    condition     = contains([256, 512, 1024, 2048, 4096, 8192, 16384], var.task_cpu)
    error_message = "task_cpu must be a supported Linux Fargate CPU size."
  }
}

variable "task_memory" {
  description = "Fargate memory in MiB, compatible with task_cpu."
  type        = number
  default     = 512
  nullable    = false

  validation {
    condition = contains(lookup({
      "256"   = [512, 1024, 2048]
      "512"   = range(1024, 4097, 1024)
      "1024"  = range(2048, 8193, 1024)
      "2048"  = range(4096, 16385, 1024)
      "4096"  = range(8192, 30721, 1024)
      "8192"  = range(16384, 61441, 4096)
      "16384" = range(32768, 122881, 8192)
    }, tostring(var.task_cpu), []), var.task_memory)
    error_message = "task_memory must be a supported memory size for the selected task_cpu."
  }
}
