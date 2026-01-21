# =============================================================================
# Data Generator Service — Dockerfile
# =============================================================================
#
# ARCHITECTURAL DECISIONS:
#
# 1. BASE IMAGE: python:3.11-slim
#    - "slim" variant reduces image size from ~900MB to ~120MB
#    - Still includes essential OS packages unlike "alpine" which uses musl
#      (musl can cause subtle bugs with some Python packages)
#
# 2. NON-ROOT USER:
#    - Running as root inside containers is a security anti-pattern
#    - If the container is compromised, the attacker only has limited privileges
#    - This is a CIS Benchmark requirement for container security
#
# 3. MULTI-STAGE ISN'T NEEDED HERE:
#    - No compiled dependencies (no C extensions)
#    - If we had packages like numpy with C deps, we'd use multi-stage builds
#
# 4. LAYER ORDERING:
#    - COPY requirements.txt before COPY . to leverage Docker layer caching
#    - Dependencies change less frequently than application code
#    - This means rebuilds after code changes skip the pip install step
# =============================================================================

FROM python:3.11-slim AS base

# ---- Metadata labels (OCI standard) ----
# These labels help with image management in registries and orchestrators
LABEL maintainer="mlops-team"
LABEL org.opencontainers.image.title="data-generator"
LABEL org.opencontainers.image.description="Log-generating microservice for AIOps pipeline"
LABEL org.opencontainers.image.version="1.0.0"

# ---- Security: Don't run as root ----
# Create a non-root user early so all subsequent operations use it where possible
RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid appuser --shell /bin/bash --create-home appuser

# ---- OS-level dependencies ----
# We install curl for the health check, then clean up apt cache to reduce image size
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

# ---- Application setup ----
WORKDIR /app

# Copy requirements first (layer caching optimization)
COPY requirements.txt .

# Install Python dependencies
# --no-cache-dir: Don't store pip cache inside the image (saves ~50MB)
# --no-compile: Skip .pyc generation at install time (saves a few MB)
RUN pip install --no-cache-dir --no-compile -r requirements.txt

# Copy application code
COPY . .

# Create the output directory for log files and set ownership
RUN mkdir -p /data/logs && chown -R appuser:appuser /data/logs /app

# ---- Switch to non-root user ----
USER appuser

# ---- Environment variables ----
# PYTHONUNBUFFERED=1: Ensures print() and logging output appears immediately
# in Docker logs. Without this, Python buffers stdout and you'd see delayed logs.
ENV PYTHONUNBUFFERED=1
ENV LOG_RATE=1.0
ENV ANOMALY_RATE=0.05
ENV OUTPUT_DIR=/data/logs
ENV LOG_TO_STDOUT=true

# ---- Health check ----
# Docker and orchestrators use this to determine if the container is healthy
# We check if the Python process is running
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD pgrep -f "python app.py" || exit 1

# ---- Entrypoint ----
# Using python directly (not python3) because the base image aliases it
CMD ["python", "app.py"]
