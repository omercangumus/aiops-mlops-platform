# =============================================================================
# IAM Configuration — Identity and Access Management
# =============================================================================
#
# SECURITY PRINCIPLE: Least Privilege
# Each IAM role should have ONLY the permissions it needs — no more.
# The EC2 instance needs to:
# 1. Read/write ML models from S3
# 2. Push CloudWatch metrics and logs
# 3. Use SSM for remote access (no SSH needed)
#
# WHY INSTANCE PROFILE?
# An instance profile is the way to attach an IAM role to an EC2 instance.
# This is more secure than using access keys because:
# - No credentials to manage or rotate
# - Automatic credential rotation by AWS STS
# - Credentials never leave the instance (not in env vars or config files)
# =============================================================================

# ---- IAM Role ----
# The role defines WHAT can assume it (trust policy)
resource "aws_iam_role" "ec2_role" {
  name = "${var.project_name}-ec2-role-${var.environment}"

  # Trust policy: Only EC2 service can assume this role
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRole"
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
      }
    ]
  })

  tags = {
    Name = "${var.project_name}-ec2-role-${var.environment}"
  }
}

# ---- S3 Access Policy ----
# Allows the EC2 instance to read/write ML models in the S3 bucket
resource "aws_iam_role_policy" "s3_access" {
  name = "${var.project_name}-s3-access"
  role = aws_iam_role.ec2_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket",
          "s3:DeleteObject",
        ]
        Resource = [
          aws_s3_bucket.models.arn,
          "${aws_s3_bucket.models.arn}/*",
        ]
      }
    ]
  })
}

# ---- CloudWatch Policy ----
# Allows pushing custom metrics and logs to CloudWatch
resource "aws_iam_role_policy" "cloudwatch_access" {
  name = "${var.project_name}-cloudwatch-access"
  role = aws_iam_role.ec2_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "cloudwatch:PutMetricData",
          "cloudwatch:GetMetricData",
          "cloudwatch:ListMetrics",
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams",
        ]
        Resource = "*"
      }
    ]
  })
}

# ---- SSM Policy (for remote access without SSH) ----
# AWS Systems Manager Session Manager provides:
# - Browser-based shell access
# - No inbound ports needed
# - Full audit trail in CloudTrail
resource "aws_iam_role_policy_attachment" "ssm" {
  role       = aws_iam_role.ec2_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

# ---- Instance Profile ----
# Wrapper that allows attaching the IAM role to EC2 instances
resource "aws_iam_instance_profile" "ec2_profile" {
  name = "${var.project_name}-ec2-profile-${var.environment}"
  role = aws_iam_role.ec2_role.name
}
