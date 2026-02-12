"""
Abstract interfaces for the domain layer.

This is arguably the most important file in the project. These ABCs
define the contracts between layers — every concrete implementation
in the infrastructure layer must satisfy one of these interfaces.

I split the interfaces into three (predict, store, observe) instead of
one big "ModelService" because of Interface Segregation. A class that
only needs to predict shouldn't have to implement save_model() too.

The dependency flow:
  Infrastructure implements these → Domain defines these → Application uses these
  (outer)                           (inner)                 (middle)

So both the outer and middle layers depend on the inner layer.
Nothing depends outward. That's the whole point of Clean Architecture.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional

from domain.entities import ModelMetadata, PredictionRequest, PredictionResult


class AnomalyDetector(ABC):
    """
    Interface for anomaly detection algorithms.

    This is the Strategy pattern — we can swap IsolationForest for
    an Autoencoder or LSTM without touching any of the calling code.
    The PredictionService just calls detector.predict() and doesn't
    care what's happening underneath.

    Any new detector class needs to implement these three methods.
    That's it. No registration, no config changes (well, except
    adding it to the factory registry, but that's one line).
    """

    @abstractmethod
    def predict(self, request: PredictionRequest) -> PredictionResult:
        """Run anomaly detection on a single event."""
        ...

    @abstractmethod
    def predict_batch(self, requests: list[PredictionRequest]) -> list[PredictionResult]:
        """Run anomaly detection on multiple events at once."""
        ...

    @abstractmethod
    def get_model_metadata(self) -> ModelMetadata:
        """Return info about the currently loaded model."""
        ...


class ModelRepository(ABC):
    """
    Interface for model storage — the Repository pattern.

    Hides where models are actually stored. Could be local disk,
    S3, a database, whatever. The application layer just says
    "load this model" and gets it back without caring about the details.

    This also makes testing way easier — you can mock this with
    an in-memory implementation instead of hitting real S3.
    """

    @abstractmethod
    def load_model(self, model_name: str = "model_latest.pkl") -> dict:
        """Load a model bundle from storage."""
        ...

    @abstractmethod
    def save_model(self, model_bundle: dict, model_name: str) -> str:
        """Save a model bundle and return the storage path/URI."""
        ...

    @abstractmethod
    def list_models(self) -> list[str]:
        """List all available model files."""
        ...

    @abstractmethod
    def model_exists(self, model_name: str) -> bool:
        """Check if a specific model exists."""
        ...


class MetricsTracker(ABC):
    """
    Interface for observability — inspired by the Observer pattern.

    The prediction service calls these methods to record what happened,
    but it has no idea if we're using Prometheus, Datadog, or just
    printing to stdout. That's the point.

    If we ever switch monitoring tools, we write a new implementation
    of this interface and swap it in the dependency container. Zero
    changes to business logic.
    """

    @abstractmethod
    def record_prediction(self, result: PredictionResult, endpoint: str = "/predict") -> None:
        """Record a successful prediction (latency, result type, etc.)."""
        ...

    @abstractmethod
    def record_error(self, error_type: str, endpoint: str = "/predict") -> None:
        """Record an error occurrence."""
        ...

    @abstractmethod
    def record_model_load(self, load_time_seconds: float, version: str) -> None:
        """Record how long it took to load a model."""
        ...

    @abstractmethod
    def increment_active_requests(self) -> None:
        """Track that a new request started processing."""
        ...

    @abstractmethod
    def decrement_active_requests(self) -> None:
        """Track that a request finished processing."""
        ...
