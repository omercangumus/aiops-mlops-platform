# =============================================================================
# EC2 Instance — Application Server
# =============================================================================
#
# DEPLOYMENT STRATEGY:
# We deploy the application as Docker containers on a single EC2 instance.
# This is a good starting point because:
# 1. Simple to understand and debug
# 2. Cost-effective for dev/staging environments
# 3. Easy to migrate to ECS/EKS later (already Dockerized)
#
# SCALING PATH:
# EC2 → ECS Fargate → EKS (Kubernetes)
# Each step adds complexity but also adds:
# - Auto-scaling (ECS)
# - Service mesh and canary deployments (EKS)
# - Multi-region deployment (EKS)
#
# USER DATA SCRIPT:
# The user_data script runs once at instance launch and:
# 1. Installs Docker and Docker Compose
# 2. Configures Docker daemon
# 3. Pulls and starts the application containers
# This is a bootstrap pattern common for EC2-based deployments.
# =============================================================================

# Get latest Amazon Linux 2023 AMI
# WHY AL2023: AWS-optimized, long-term support, minimal attack surface,
# and pre-configured for AWS services (SSM agent, etc.)
data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# ---- EC2 Instance ----
resource "aws_instance" "app" {
  ami                    = data.aws_ami.amazon_linux.id
  instance_type          = var.ec2_instance_type
  subnet_id              = aws_subnet.public[0].id
  vpc_security_group_ids = [aws_security_group.app.id]
  iam_instance_profile   = aws_iam_instance_profile.ec2_profile.name

  # Only attach key pair if provided (SSM is preferred for access)
  key_name = var.ec2_key_pair_name != "" ? var.ec2_key_pair_name : null

  # Root volume configuration
  root_block_device {
    volume_type           = "gp3"      # Latest generation, better price/performance than gp2
    volume_size           = 30          # GB — enough for Docker images and logs
    encrypted             = true        # Encrypt at rest (compliance requirement)
    delete_on_termination = true        # Clean up when instance is destroyed

    tags = {
      Name = "${var.project_name}-root-volume-${var.environment}"
    }
  }

  # Enable detailed monitoring (1-minute intervals instead of 5-minute)
  # Required for responsive CloudWatch alarms
  monitoring = true

  # User data script: Bootstrap the instance with Docker
  user_data = base64encode(templatefile("${path.module}/user_data.sh", {
    project_name = var.project_name
    environment  = var.environment
    s3_bucket    = var.model_bucket_name
    aws_region   = var.aws_region
  }))

  tags = {
    Name = "${var.project_name}-app-${var.environment}"
    Role = "application-server"
  }

  # Prevent accidental termination in production
  # Set to true for production environments
  disable_api_termination = var.environment == "prod" ? true : false
}
