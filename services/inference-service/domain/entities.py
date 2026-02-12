"""
Domain entities — the data structures our business logic works with.

These are plain frozen dataclasses, not Pydantic models. I kept them
framework-free on purpose so the domain layer stays independent.
Pydantic stuff lives in the presentation layer where it actually makes
sense (HTTP validation, Swagger docs, etc.).

Frozen dataclasses are immutable — once you create one, you can't change it.
That saves us from a whole category of bugs around shared state, especially
when multiple async request handlers are running concurrently.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class PredictionRequest:
    """
    Represents a single prediction input.

    These fields map directly to the features we trained on.
    If someone adds a new feature to the training pipeline,
    they'll need to add it here too — that's intentional,
    it forces us to keep training and inference in sync.
    """
    latency_ms: float
    order_amount: float
    quantity: int
    http_status: int
    hour_of_day: Optional[int] = None

    def __post_init__(self):
        """Basic sanity checks — catches obvious data issues early."""
        if self.latency_ms < 0:
            raise ValueError("latency_ms must be non-negative")
        if self.order_amount < 0:
            raise ValueError("order_amount must be non-negative")
        if self.quantity < 0:
            raise ValueError("quantity must be non-negative")
        if self.hour_of_day is not None and not (0 <= self.hour_of_day <= 23):
            raise ValueError("hour_of_day must be between 0 and 23")

    def to_feature_dict(self) -> dict:
        """
        Returns a dict matching the feature columns used during training.
        If hour_of_day wasn't provided, we default to the current UTC hour.
        """
        return {
            "latency_ms": self.latency_ms,
            "order_amount": self.order_amount,
            "quantity": self.quantity,
            "http_status": self.http_status,
            "hour_of_day": self.hour_of_day if self.hour_of_day is not None
            else datetime.now(timezone.utc).hour,
        }


@dataclass(frozen=True)
class PredictionResult:
    """
    The output of an anomaly prediction.

    `confidence` is a simple string ("high"/"medium"/"low") rather than
    a raw number, because downstream consumers (alerts, dashboards) find
    it much easier to set thresholds on categories than on floats.
    The raw anomaly_score is still here if you need it.
    """
    is_anomaly: bool
    anomaly_score: float
    confidence: str  # "high", "medium", "low"
    model_version: str
    prediction_time_ms: float
    timestamp: str

    def __post_init__(self):
        if self.confidence not in ("high", "medium", "low"):
            raise ValueError(
                f"confidence must be 'high', 'medium', or 'low', got '{self.confidence}'"
            )


@dataclass(frozen=True)
class ModelMetadata:
    """
    Info about a loaded model — version, training time, features, etc.

    We keep this separate from the actual sklearn model object because
    the domain layer shouldn't know about sklearn internals. This way
    the rest of the app can check model info without importing ML libs.
    """
    version: str
    trained_at: str
    feature_columns: list = field(default_factory=list)
    hyperparameters: dict = field(default_factory=dict)
    is_loaded: bool = False


@dataclass(frozen=True)
class BatchPredictionResult:
    """Aggregated results for batch predictions, with summary stats."""
    predictions: list  # List[PredictionResult]
    total: int
    anomaly_count: int
    normal_count: int
