# =============================================================================
# Terraform Outputs
# =============================================================================
# Outputs expose key values after terraform apply.
# Useful for:
# - Other Terraform modules that reference this infrastructure
# - CI/CD pipelines that need resource IDs
# - Quick reference after deployment
# =============================================================================

output "vpc_id" {
  description = "ID of the created VPC"
  value       = aws_vpc.main.id
}

output "public_subnet_ids" {
  description = "IDs of the public subnets"
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "IDs of the private subnets"
  value       = aws_subnet.private[*].id
}

output "ec2_instance_id" {
  description = "ID of the application EC2 instance"
  value       = aws_instance.app.id
}

output "ec2_public_ip" {
  description = "Public IP of the application EC2 instance"
  value       = aws_instance.app.public_ip
}

output "ec2_public_dns" {
  description = "Public DNS of the application EC2 instance"
  value       = aws_instance.app.public_dns
}

output "s3_bucket_name" {
  description = "Name of the S3 bucket for ML models"
  value       = aws_s3_bucket.models.id
}

output "s3_bucket_arn" {
  description = "ARN of the S3 bucket for ML models"
  value       = aws_s3_bucket.models.arn
}

output "sns_topic_arn" {
  description = "ARN of the SNS topic for alarm notifications"
  value       = aws_sns_topic.alarms.arn
}

output "security_group_id" {
  description = "ID of the application security group"
  value       = aws_security_group.app.id
}

output "inference_service_url" {
  description = "URL of the inference service API"
  value       = "http://${aws_instance.app.public_ip}:8000"
}

output "prometheus_url" {
  description = "URL of the Prometheus dashboard"
  value       = "http://${aws_instance.app.public_ip}:9090"
}
