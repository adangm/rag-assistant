mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }
}

variables {
  budget_email = "owner@example.com"
}

run "accept_default_budget" {
  command = plan
}

run "reject_zero_budget" {
  command = plan

  variables {
    budget_limit_usd = 0
  }

  expect_failures = [var.budget_limit_usd]
}

run "reject_invalid_email" {
  command = plan

  variables {
    budget_email = "not-an-email"
  }

  expect_failures = [var.budget_email]
}
