output "alb_dns_name" {
  description = "ALB hostname targeted by the API DNS CNAME."
  value       = aws_lb.api.dns_name
}

output "api_cname" {
  description = "Create this record manually at the DNS provider."
  value = {
    name  = var.api_domain
    type  = "CNAME"
    value = aws_lb.api.dns_name
  }
}

output "acm_validation_records" {
  description = "Create these DNS records manually and retain them for ACM renewal."
  value = [
    for record in aws_acm_certificate.api.domain_validation_options : {
      name  = record.resource_record_name
      type  = record.resource_record_type
      value = record.resource_record_value
    }
  ]
}

output "ecr_repository_url" {
  description = "Repository URL for the API image."
  value       = aws_ecr_repository.api.repository_url
}

output "rds_endpoint" {
  description = "Private PostgreSQL endpoint, including port."
  value       = aws_db_instance.database.endpoint
}

output "ecs_cluster_name" {
  description = "ECS cluster name."
  value       = aws_ecs_cluster.api.name
}

output "ecs_service_name" {
  description = "ECS service name."
  value       = aws_ecs_service.api.name
}

output "vpc_id" {
  description = "VPC ID to record before destroy for ENI cleanup checks."
  value       = aws_vpc.main.id
}
