# =============================================================================
# S3 Bucket — ML Model Storage
# =============================================================================
#
# ARCHITECTURAL DECISION: S3 for model storage
# S3 is the standard choice for ML model artifacts because:
# 1. 99.999999999% (11 nines) durability — models won't be lost
# 2. Versioning — track every model version automatically
# 3. Lifecycle policies — auto-delete old models to save costs
# 4. Cross-region replication — distribute models globally
# 5. IAM integration — fine-grained access control
#
# VERSIONING:
# S3 versioning is CRITICAL for ML model management:
# - Every model upload creates a new version (not overwritten)
# - Can roll back to any previous model version instantly
# - Enables A/B testing between model versions
# - Provides audit trail for model governance/compliance
# =============================================================================

resource "aws_s3_bucket" "models" {
  bucket = "${var.model_bucket_name}-${var.environment}"

  # Force delete all objects when destroying the bucket
  # Set to false in production to prevent accidental data loss
  force_destroy = var.environment != "prod"

  tags = {
    Name    = "${var.project_name}-models-${var.environment}"
    Purpose = "ml-model-storage"
  }
}

# ---- Enable Versioning ----
resource "aws_s3_bucket_versioning" "models" {
  bucket = aws_s3_bucket.models.id

  versioning_configuration {
    status = "Enabled"
  }
}

# ---- Server-Side Encryption ----
# Encrypt all objects at rest using AES-256 (AWS managed keys)
# COMPLIANCE: Required by most security frameworks (SOC2, ISO 27001)
resource "aws_s3_bucket_server_side_encryption_configuration" "models" {
  bucket = aws_s3_bucket.models.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true  # Reduces KMS costs if using KMS later
  }
}

# ---- Block Public Access ----
# SECURITY: ML models should NEVER be publicly accessible
# This is a defense-in-depth measure on top of IAM policies
resource "aws_s3_bucket_public_access_block" "models" {
  bucket = aws_s3_bucket.models.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# ---- Lifecycle Policy ----
# Auto-manage old model versions to control storage costs
resource "aws_s3_bucket_lifecycle_configuration" "models" {
  bucket = aws_s3_bucket.models.id

  rule {
    id     = "archive-old-models"
    status = "Enabled"

    # Move old model versions to cheaper storage after 30 days
    noncurrent_version_transition {
      noncurrent_days = 30
      storage_class   = "STANDARD_IA"  # Infrequent Access — 40% cheaper
    }

    # Delete very old model versions after 90 days
    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}
