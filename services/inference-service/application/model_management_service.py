"""
Model management service — handles loading, reloading, and versioning models.

I kept this separate from PredictionService on purpose. Prediction logic
and model lifecycle management change for different reasons:
- prediction changes when we tweak scoring or confidence thresholds
- model management changes when we add a new storage backend or caching layer

Having them in one class would violate Single Responsibility.
"""

import logging
import time

from domain.entities import ModelMetadata
from domain.exceptions import ModelLoadError, ModelNotFoundError
from domain.interfaces import MetricsTracker, ModelRepository

logger = logging.getLogger("application.model_management")


class ModelManagementService:
    """
    Handles model lifecycle — loading at startup, hot-reloading on demand,
    and keeping track of the current model version.
    """

    def __init__(
        self,
        model_repository: ModelRepository,
        metrics_tracker: MetricsTracker,
    ):
        self._repository = model_repository
        self._metrics = metrics_tracker
        self._current_model_bundle: dict = {}
        self._current_metadata: ModelMetadata = ModelMetadata(
            version="none", trained_at="never", is_loaded=False
        )

    def load_model(self, model_name: str = "model_latest.pkl") -> dict:
        """
        Load a model from the repository and cache it in memory.

        The repository handles the actual loading (local disk, S3, etc.)
        We just track timing metrics and store the result.
        """
        logger.info(f"Loading model: {model_name}")
        start_time = time.time()

        try:
            model_bundle = self._repository.load_model(model_name)
            load_time = time.time() - start_time

            self._current_model_bundle = model_bundle
            self._current_metadata = ModelMetadata(
                version=model_bundle.get("version", "unknown"),
                trained_at=model_bundle.get("trained_at", "unknown"),
                feature_columns=model_bundle.get("feature_columns", []),
                hyperparameters=model_bundle.get("hyperparameters", {}),
                is_loaded=True,
            )

            self._metrics.record_model_load(
                load_time, self._current_metadata.version
            )

            logger.info(
                f"Model loaded — version: {self._current_metadata.version}, "
                f"took {load_time:.3f}s"
            )

            return model_bundle

        except (ModelNotFoundError, ModelLoadError):
            raise
        except Exception as e:
            raise ModelLoadError(model_name, str(e))

    def reload_model(self, model_name: str = "model_latest.pkl") -> ModelMetadata:
        """
        Hot-reload: load the new model first, then swap in.

        If the new model fails to load, the old one stays active.
        This way we never have a window where no model is available.
        """
        logger.info(f"Reloading model: {model_name}")
        self.load_model(model_name)
        logger.info(f"Model reloaded — new version: {self._current_metadata.version}")
        return self._current_metadata

    def get_current_metadata(self) -> ModelMetadata:
        """Get info about the currently loaded model."""
        return self._current_metadata

    def get_current_model_bundle(self) -> dict:
        """Get the actual model bundle (model + scaler + metadata)."""
        if not self._current_model_bundle:
            raise ModelNotFoundError(
                "model_latest.pkl",
                searched_locations=["memory_cache"]
            )
        return self._current_model_bundle
