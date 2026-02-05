"""
Local model repository — loads and saves models from the local filesystem.

This is the simplest repository implementation. In Docker, models
sit in /app/models (baked into the image or mounted as a volume).
In local dev, they're wherever MODEL_DIR points to.

We keep this separate from the S3 repository because each storage
backend has its own quirks and error handling. Mixing them together
would make the code harder to reason about and test.
"""

import glob
import logging
import os
import time

import joblib

from domain.exceptions import ModelLoadError, ModelNotFoundError, ModelSaveError
from domain.interfaces import ModelRepository

logger = logging.getLogger("infrastructure.persistence.local_repository")


class LocalModelRepository(ModelRepository):
    """
    Reads and writes model files on the local filesystem.
    Used for local development and as the first fallback in the composite chain.
    """

    def __init__(self, model_dir: str):
        self._model_dir = model_dir
        os.makedirs(model_dir, exist_ok=True)

    def load_model(self, model_name: str = "model_latest.pkl") -> dict:
        """
        Load a model bundle from disk using joblib.

        Quick note on security: joblib.load() can run arbitrary code,
        so only load models you trust. In a real prod setup you'd want
        to verify checksums before loading.
        """
        filepath = os.path.join(self._model_dir, model_name)

        if not os.path.exists(filepath):
            raise ModelNotFoundError(
                model_name=model_name,
                searched_locations=[self._model_dir],
            )

        try:
            logger.info(f"Loading model from local: {filepath}")
            start_time = time.time()

            model_bundle = joblib.load(filepath)
            load_time = time.time() - start_time

            logger.info(
                f"Model loaded from local in {load_time:.3f}s — "
                f"version: {model_bundle.get('version', 'unknown')}"
            )
            return model_bundle

        except Exception as e:
            raise ModelLoadError(model_name, f"Local load failed: {str(e)}")

    def save_model(self, model_bundle: dict, model_name: str) -> str:
        """Save a model bundle to local disk."""
        filepath = os.path.join(self._model_dir, model_name)

        try:
            joblib.dump(model_bundle, filepath)
            file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
            logger.info(f"Model saved: {filepath} ({file_size_mb:.2f} MB)")
            return filepath

        except Exception as e:
            raise ModelSaveError(model_name, "local", str(e))

    def list_models(self) -> list[str]:
        """List all .pkl files in the models directory."""
        pattern = os.path.join(self._model_dir, "*.pkl")
        files = glob.glob(pattern)
        return [os.path.basename(f) for f in sorted(files)]

    def model_exists(self, model_name: str) -> bool:
        filepath = os.path.join(self._model_dir, model_name)
        return os.path.exists(filepath)
