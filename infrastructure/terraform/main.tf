# =============================================================================
# Terraform Main Configuration — AIOps Infrastructure
# =============================================================================
#
# ARCHITECTURAL DECISION: Why Terraform?
# - Infrastructure as Code (IaC): Version-controlled, reviewable, reproducible
# - Multi-cloud support: Can extend to GCP/Azure without rewriting
# - State management: Tracks what exists vs. what's defined
# - Plan before apply: See changes before they happen (critical in production)
#
# BACKEND CONFIGURATION:
# Using S3 backend for remote state storage. This enables:
# - Team collaboration (shared state)
# - State locking via DynamoDB (prevents concurrent modifications)
# - State encryption at rest
# In a solo/dev environment, you can use local backend instead.
# =============================================================================

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # Remote backend (uncomment and configure for production)
  # backend "s3" {
  #   bucket         = "your-terraform-state-bucket"
  #   key            = "cloud-order-system/terraform.tfstate"
  #   region         = "eu-west-1"
  #   dynamodb_table = "terraform-state-lock"
  #   encrypt        = true
  # }
}

# AWS Provider Configuration
# DECISION: Region is variable-driven for environment flexibility
provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "cloud-order-system"
      Environment = var.environment
      ManagedBy   = "terraform"
      Team        = "mlops"
    }
  }
}
