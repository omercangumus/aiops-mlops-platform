# =============================================================================
# VPC Configuration — Network Foundation
# =============================================================================
#
# ARCHITECTURAL DECISION: Custom VPC vs. Default VPC
# We create a custom VPC because:
# 1. Control over CIDR ranges (avoid IP conflicts with other VPCs)
# 2. Public/private subnet separation (security best practice)
# 3. Custom route tables and NACLs
# 4. VPC peering and Transit Gateway compatibility
#
# NETWORK TOPOLOGY:
# ┌─────────────────────────────────────────────────┐
# │ VPC: 10.0.0.0/16                                │
# │                                                   │
# │  ┌──────────────┐    ┌──────────────┐           │
# │  │ Public Subnet │    │ Public Subnet │          │
# │  │ 10.0.1.0/24  │    │ 10.0.2.0/24  │          │
# │  │ (AZ-a)       │    │ (AZ-b)       │          │
# │  └──────┬───────┘    └──────┬───────┘           │
# │         │  Internet Gateway  │                    │
# │  ┌──────┴───────┐    ┌──────┴───────┐           │
# │  │ Private Sub  │    │ Private Sub   │          │
# │  │ 10.0.10.0/24 │    │ 10.0.20.0/24 │          │
# │  │ (AZ-a)       │    │ (AZ-b)       │          │
# │  └──────────────┘    └──────────────┘           │
# │                                                   │
# └─────────────────────────────────────────────────┘
#
# WHY 2 AVAILABILITY ZONES?
# Multi-AZ deployment provides high availability. If one AZ goes down
# (hardware failure, power outage), the application continues in the other.
# This is the minimum recommended for production workloads.
# =============================================================================

# ---- VPC ----
resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true   # Required for ECS, RDS, and other AWS services
  enable_dns_hostnames = true   # Required for public DNS names on EC2 instances

  tags = {
    Name = "${var.project_name}-vpc-${var.environment}"
  }
}

# ---- Internet Gateway ----
# Required for public subnets to access the internet
# Without this, instances in public subnets cannot reach the internet
resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${var.project_name}-igw-${var.environment}"
  }
}

# ---- Public Subnets ----
# Instances here get public IPs and can be reached from the internet
# USE CASE: Load balancers, bastion hosts, NAT gateways
resource "aws_subnet" "public" {
  count = length(var.public_subnet_cidrs)

  vpc_id                  = aws_vpc.main.id
  cidr_block              = var.public_subnet_cidrs[count.index]
  availability_zone       = var.availability_zones[count.index]
  map_public_ip_on_launch = true  # Auto-assign public IPs

  tags = {
    Name = "${var.project_name}-public-${var.availability_zones[count.index]}-${var.environment}"
    Tier = "public"
  }
}

# ---- Private Subnets ----
# Instances here have no direct internet access (more secure)
# USE CASE: Application servers, databases, internal services
resource "aws_subnet" "private" {
  count = length(var.private_subnet_cidrs)

  vpc_id            = aws_vpc.main.id
  cidr_block        = var.private_subnet_cidrs[count.index]
  availability_zone = var.availability_zones[count.index]

  tags = {
    Name = "${var.project_name}-private-${var.availability_zones[count.index]}-${var.environment}"
    Tier = "private"
  }
}

# ---- Public Route Table ----
# Routes traffic from public subnets to the internet via IGW
resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"           # All internet traffic
    gateway_id = aws_internet_gateway.main.id  # Goes through IGW
  }

  tags = {
    Name = "${var.project_name}-public-rt-${var.environment}"
  }
}

# Associate public subnets with the public route table
resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

# ---- Private Route Table ----
# Private subnets have no route to IGW (no internet access by default)
# In production, you'd add a NAT Gateway for outbound-only internet access
resource "aws_route_table" "private" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = "${var.project_name}-private-rt-${var.environment}"
  }
}

# Associate private subnets with the private route table
resource "aws_route_table_association" "private" {
  count = length(aws_subnet.private)

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}
