output "state_bucket_name" {
  description = "Bucket to supply to infra/main with -backend-config."
  value       = aws_s3_bucket.state.id
}

output "main_backend_config" {
  description = "Exact S3 backend values for infra/main; only bucket is supplied at init."
  value = {
    bucket       = aws_s3_bucket.state.id
    key          = "main/terraform.tfstate"
    region       = "us-east-1"
    use_lockfile = true
    encrypt      = true
  }
}
