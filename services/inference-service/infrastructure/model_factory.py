"""
Model factory — creates the right detector from a stored model bundle.

Instead of everyone knowing how to instantiate an IsolationForestDetector
(load the bundle, extract the model/scaler/columns, create the object),
we centralize that logic here. One place to change if we add new algorithms.

The _DETECTOR_MAP registry makes it easy to extend — just add a new entry
and the factory can create it. No changes to calling code needed.
"""

import logging
from typing import Optional

from domain.exceptions import ModelLoadError
from domain.interfaces import AnomalyDetector, ModelRepository
from infrastructure.detection.isolation_forest_detector import (
    IsolationForestDetector,
)
from infrastructure.model_cache_manager import ModelCacheManager

logger = logging.getLogger("infrastructure.model_factory")


class ModelFactory:
    """
    Creates AnomalyDetector instances from model bundles.

    Usage:
        factory = ModelFactory(repository)
        detector = factory.create_detector("model_latest.pkl")
    """

    # add new model types here as you build them
    _DETECTOR_MAP = {
        "isolation_forest": IsolationForestDetector,
        # "autoencoder": AutoencoderDetector,  # future
        # "lstm": LSTMDetector,                # future
    }

    def __init__(self, model_repository: ModelRepository):
        self._repository = model_repository
        self._cache = ModelCacheManager.get_instance()

    def create_detector(
        self,
        model_name: str = "model_latest.pkl",
        model_type: Optional[str] = None,
        use_cache: bool = True,
    ) -> AnomalyDetector:
        """
        Load a model and create the appropriate detector.

        Checks the singleton cache first, falls back to the repository chain.
        The model bundle's "model_type" field tells us which detector class
        to instantiate (defaults to isolation_forest).
        """
        # check cache first
        if use_cache:
            cached = self._cache.get_model(model_name)
            if cached:
                logger.info(f"Using cached model: {model_name}")
                return self._create_from_bundle(cached, model_type)

        # not cached, load from repository
        logger.info(f"Loading model from repository: {model_name}")
        model_bundle = self._repository.load_model(model_name)

        if use_cache:
            self._cache.set_model(model_name, model_bundle)

        return self._create_from_bundle(model_bundle, model_type)

    def _create_from_bundle(
        self, model_bundle: dict, model_type: Optional[str] = None
    ) -> AnomalyDetector:
        """
        Given a model bundle dict, figure out the right detector class
        and instantiate it with the model, scaler, and feature columns.
        """
        effective_type = model_type or model_bundle.get(
            "model_type", "isolation_forest"
        )

        detector_class = self._DETECTOR_MAP.get(effective_type)
        if detector_class is None:
            raise ModelLoadError(
                model_name="unknown",
                reason=f"Unknown model type: '{effective_type}'. "
                f"Available: {list(self._DETECTOR_MAP.keys())}",
            )

        required_keys = ["model", "scaler", "feature_columns"]
        missing_keys = [k for k in required_keys if k not in model_bundle]
        if missing_keys:
            raise ModelLoadError(
                model_name="unknown",
                reason=f"Model bundle missing keys: {missing_keys}",
            )

        logger.info(
            f"Creating {effective_type} detector "
            f"(version: {model_bundle.get('version', 'unknown')})"
        )

        return detector_class(
            model=model_bundle["model"],
            scaler=model_bundle["scaler"],
            feature_columns=model_bundle["feature_columns"],
            version=model_bundle.get("version", "unknown"),
        )

    @classmethod
    def register_detector_type(cls, type_name: str, detector_class: type) -> None:
        """
        Register a new detector type at runtime.
        Handy for plugin-style extensions without modifying source code.
        """
        if not issubclass(detector_class, AnomalyDetector):
            raise TypeError(
                f"{detector_class.__name__} must implement AnomalyDetector"
            )
        cls._DETECTOR_MAP[type_name] = detector_class
        logger.info(f"Registered detector type: {type_name}")
