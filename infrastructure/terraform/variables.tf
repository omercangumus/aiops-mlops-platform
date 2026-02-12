# =============================================================================
# Terraform Variables — Input Configuration
# =============================================================================
#
# BEST PRACTICE: Define all configurable values as variables.
# This makes the infrastructure reusable across environments
# (dev, staging, prod) by simply changing variable values.
#
# NAMING CONVENTION:
# - Use snake_case
# - Prefix with the resource type when ambiguous (e.g., ec2_instance_type)
# - Always provide description and type
# - Use defaults for dev-friendly values, override in production
# =============================================================================

variable "aws_region" {
  description = "AWS region to deploy infrastructure"
  type        = string
  default     = "eu-west-1"
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be one of: dev, staging, prod"
  }
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "cloud-order-system"
}

# ---- VPC Variables ----
variable "vpc_cidr" {
  description = "CIDR block for the VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public subnets (one per AZ)"
  type        = list(string)
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
}

variable "private_subnet_cidrs" {
  description = "CIDR blocks for private subnets (one per AZ)"
  type        = list(string)
  default     = ["10.0.10.0/24", "10.0.20.0/24"]
}

variable "availability_zones" {
  description = "Availability zones to use"
  type        = list(string)
  default     = ["eu-west-1a", "eu-west-1b"]
}

# ---- EC2 Variables ----
variable "ec2_instance_type" {
  description = <<-EOT
    EC2 instance type for the application server.
    SIZING GUIDE:
    - t3.micro:  Dev/testing (2 vCPU, 1 GB RAM) — Free tier eligible
    - t3.small:  Light production (2 vCPU, 2 GB RAM)
    - t3.medium: Standard production (2 vCPU, 4 GB RAM) — Recommended
    - c5.large:  Compute-intensive inference (2 vCPU, 4 GB RAM, better CPU)
  EOT
  type        = string
  default     = "t3.medium"
}

variable "ec2_key_pair_name" {
  description = "Name of the EC2 key pair for SSH access (optional, SSM preferred)"
  type        = string
  default     = ""
}

# ---- S3 Variables ----
variable "model_bucket_name" {
  description = "S3 bucket name for ML model storage (must be globally unique)"
  type        = string
  default     = "cloud-order-system-models"
}

# ---- CloudWatch Variables ----
variable "alarm_email" {
  description = "Email address for CloudWatch alarm notifications"
  type        = string
  default     = ""
}

variable "cpu_alarm_threshold" {
  description = "CPU utilization percentage threshold for CloudWatch alarm"
  type        = number
  default     = 80
}
