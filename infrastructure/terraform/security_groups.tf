# =============================================================================
# Security Groups — Network Access Control
# =============================================================================
#
# SECURITY DESIGN PRINCIPLES:
# 1. Least privilege: Only allow necessary ports
# 2. Specific CIDR ranges: Avoid 0.0.0.0/0 where possible
# 3. Separate SGs per service: Enables fine-grained access control
# 4. Egress rules: Control outbound traffic too
#
# SECURITY GROUP vs NACL:
# - Security Groups: Stateful (return traffic auto-allowed), instance-level
# - NACLs: Stateless (must define return traffic), subnet-level
# We use Security Groups because they're more intuitive and sufficient
# for most use cases. Add NACLs for defense-in-depth in high-security envs.
# =============================================================================

# ---- Application Security Group ----
# Controls access to the EC2 instance running our Docker services
resource "aws_security_group" "app" {
  name_prefix = "${var.project_name}-app-"
  description = "Security group for AIOps application server"
  vpc_id      = aws_vpc.main.id

  # FastAPI inference service
  # WHY PORT 8000: Default uvicorn port. In production, you'd use
  # an ALB on port 443 (HTTPS) forwarding to 8000 internally.
  ingress {
    description = "FastAPI inference service"
    from_port   = 8000
    to_port     = 8000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]  # TODO: Restrict to ALB or specific IPs
  }

  # Prometheus
  # Port 9090 is Prometheus's default web UI and API port
  ingress {
    description = "Prometheus monitoring"
    from_port   = 9090
    to_port     = 9090
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]  # TODO: Restrict to monitoring VPC
  }

  # SSH access (for debugging — prefer SSM in production)
  # SECURITY NOTE: SSH should be replaced with AWS SSM Session Manager
  # in production. SSM provides:
  # - No open inbound ports needed
  # - IAM-based access control
  # - Full audit logging in CloudTrail
  ingress {
    description = "SSH access"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]  # TODO: Restrict to your IP
  }

  # Allow all outbound traffic
  # DECISION: Broad egress is common for application servers.
  # They need to reach: S3 (model download), ECR (image pull),
  # PyPI (pip install), and various AWS API endpoints.
  egress {
    description = "Allow all outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project_name}-app-sg-${var.environment}"
  }

  # Lifecycle: Create new SG before destroying old one during updates.
  # This prevents downtime when security group rules change.
  lifecycle {
    create_before_destroy = true
  }
}
