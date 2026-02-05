"""
Dependency injection container — the wiring diagram of the app.

This is the composition root. Every abstract interface gets connected
to a concrete implementation right here. If you want to change which
model repository we use, or switch from Prometheus to Datadog, this
is the one file you'd edit. Nothing else needs to change.

FastAPI's Depends() mechanism calls these functions and injects
the results into route handlers automatically.
"""

import logging
import os
from functools import lru_cache

from application.model_management_service import ModelManagementService
from application.prediction_service import PredictionService
from infrastructure.metrics.prometheus_metrics_tracker import (
    PrometheusMetricsTracker,
)
from infrastructure.model_factory import ModelFactory
from infrastructure.persistence.composite_model_repository import (
    CompositeModelRepository,
)
from infrastructure.persistence.local_model_repository import (
    LocalModelRepository,
)
from infrastructure.persistence.s3_model_repository import S3ModelRepository

logger = logging.getLogger("presentation.dependencies")

# config from environment
MODEL_DIR = os.getenv("MODEL_DIR", "/app/models")
MODEL_FILENAME = os.getenv("MODEL_FILENAME", "model_latest.pkl")
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_PREFIX = os.getenv("S3_PREFIX", "models/")


@lru_cache(maxsize=1)
def get_metrics_tracker() -> PrometheusMetricsTracker:
    """
    One metrics tracker per process. lru_cache makes it a singleton
    so we don't accidentally register prometheus metrics twice.
    """
    logger.info("Creating PrometheusMetricsTracker")
    return PrometheusMetricsTracker()


@lru_cache(maxsize=1)
def get_model_repository() -> CompositeModelRepository:
    """
    Build the repository chain. Always use local, add S3 if configured.
    The composite tries them in order: local first (fast), S3 as fallback.
    """
    repositories = [LocalModelRepository(MODEL_DIR)]

    if S3_BUCKET:
        logger.info(f"S3 repository enabled: {S3_BUCKET}")
        repositories.append(
            S3ModelRepository(bucket_name=S3_BUCKET, prefix=S3_PREFIX)
        )
    else:
        logger.info("S3 not configured, using local storage only")

    logger.info(
        f"Repository chain: {[type(r).__name__ for r in repositories]}"
    )
    return CompositeModelRepository(repositories)


@lru_cache(maxsize=1)
def get_model_factory() -> ModelFactory:
    """Factory with repository dependency injected."""
    return ModelFactory(get_model_repository())


@lru_cache(maxsize=1)
def get_model_management_service() -> ModelManagementService:
    """Application-layer service for model lifecycle."""
    return ModelManagementService(
        model_repository=get_model_repository(),
        metrics_tracker=get_metrics_tracker(),
    )


def get_prediction_service() -> PredictionService:
    """
    Application-layer service for predictions.

    Not cached because the detector might change when we reload a model.
    We create a fresh service each time pointing to the current detector.
    """
    factory = get_model_factory()

    try:
        detector = factory.create_detector(MODEL_FILENAME)
    except Exception as e:
        logger.warning(f"Model not available: {e}")
        detector = None

    if detector is None:
        raise RuntimeError(
            "No model loaded. Train a model first or check MODEL_DIR/S3_BUCKET config."
        )

    return PredictionService(
        detector=detector,
        metrics_tracker=get_metrics_tracker(),
    )
