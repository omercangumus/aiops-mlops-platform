#!/bin/bash
# =============================================================================
# EC2 User Data Script — Bootstrap Application Server
# =============================================================================
#
# This script runs ONCE when the EC2 instance first launches.
# It installs Docker, pulls the application code, and starts services.
#
# TROUBLESHOOTING:
# - Logs are at: /var/log/cloud-init-output.log
# - Check status: sudo cloud-init status
# - Re-run: sudo cloud-init clean && sudo cloud-init init
# =============================================================================

set -euo pipefail

# ---- Logging ----
exec > >(tee /var/log/user-data.log) 2>&1
echo "=== User data script started at $(date) ==="

# ---- System Updates ----
echo "Updating system packages..."
dnf update -y

# ---- Install Docker ----
echo "Installing Docker..."
dnf install -y docker git

# Start and enable Docker
systemctl start docker
systemctl enable docker

# Add ec2-user to docker group (for non-root Docker access)
usermod -aG docker ec2-user

# ---- Install Docker Compose ----
echo "Installing Docker Compose..."
DOCKER_COMPOSE_VERSION="v2.24.0"
curl -L "https://github.com/docker/compose/releases/download/$${DOCKER_COMPOSE_VERSION}/docker-compose-$(uname -s)-$(uname -m)" \
  -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# ---- Environment Configuration ----
echo "Configuring environment..."
cat > /etc/environment << 'EOF'
PROJECT_NAME=${project_name}
ENVIRONMENT=${environment}
S3_BUCKET=${s3_bucket}
AWS_DEFAULT_REGION=${aws_region}
EOF

# ---- Application Directory ----
mkdir -p /opt/${project_name}
chown ec2-user:ec2-user /opt/${project_name}

echo "=== User data script completed at $(date) ==="
echo "Instance is ready for application deployment."
