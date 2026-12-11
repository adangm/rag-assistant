mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b"] }
  }
}

mock_provider "random" {}

variables {
  api_domain = "rag-api.logosfirst.dev"
}

run "accept_m0_defaults" {
  command = plan
}

run "reject_unowned_domain" {
  command = plan

  variables {
    api_domain = "logosfirst.dev.example.com"
  }

  expect_failures = [var.api_domain]
}

run "reject_url_instead_of_hostname" {
  command = plan

  variables {
    api_domain = "https://rag-api.logosfirst.dev"
  }

  expect_failures = [var.api_domain]
}

run "reject_image_tag_with_whitespace" {
  command = plan

  variables {
    image_tag = "invalid tag"
  }

  expect_failures = [var.image_tag]
}

run "reject_mismatched_postgresql_major" {
  command = plan

  variables {
    db_engine_version = "16"
  }

  expect_failures = [var.db_engine_version]
}

run "reject_incompatible_task_size" {
  command = plan

  variables {
    task_cpu    = 256
    task_memory = 4096
  }

  expect_failures = [var.task_memory]
}

run "accept_larger_task_size" {
  command = plan

  variables {
    task_cpu    = 512
    task_memory = 1024
  }
}
