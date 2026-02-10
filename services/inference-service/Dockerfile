# Inference Service — Multi-Stage Dockerfile
#
# Stage 1 (builder): install all Python deps with build tools
# Stage 2 (runtime): copy only the installed packages + app code
#
# This cuts build time because heavy packages (numpy, scikit-learn)
# are compiled in the builder stage and cached. Runtime image stays
# small since it doesn't carry gcc/build-essential.

# ---- BUILD STAGE ----
FROM python:3.11-slim AS builder

# gcc and friends for compiling C extensions (numpy, scikit-learn)
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc g++ build-essential && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---- RUNTIME STAGE ----
FROM python:3.11-slim AS runtime

LABEL maintainer="AI Operations Team"
LABEL description="Anomaly detection inference service"
LABEL version="2.0.0"

# non-root user for security
RUN groupadd --gid 1000 appuser && \
    useradd --uid 1000 --gid 1000 --create-home appuser

# only curl needed at runtime (for health check)
RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

# copy pre-built Python packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# copy application code
COPY . .

# model directory
RUN mkdir -p /app/models && chown appuser:appuser /app/models

USER appuser

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV MODEL_DIR=/app/models
ENV MODEL_FILENAME=model_latest.pkl

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=15s \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
