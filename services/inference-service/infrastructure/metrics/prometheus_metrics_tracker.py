"""
Prometheus metrics tracker — the Observer pattern in action.

The prediction service calls recorder methods like record_prediction()
without knowing this is Prometheus behind the scenes. If we switch to
Datadog tomorrow, we write a new DatadogMetricsTracker, swap it in the
dependency container, and done.

Prometheus naming conventions:
- prefix with service name: inference_*
- counters end with _total
- use labels for dimensions, not separate metric names
  (good: error_total{type="timeout"}, bad: error_timeout_count)
"""

import logging

from prometheus_client import Counter, Gauge, Histogram

from domain.entities import PredictionResult
from domain.interfaces import MetricsTracker

logger = logging.getLogger("infrastructure.metrics.prometheus")


class PrometheusMetricsTracker(MetricsTracker):
    """Tracks service metrics using Prometheus client library."""

    def __init__(self):
        # how long each request takes
        self._request_latency = Histogram(
            "inference_request_latency_seconds",
            "Request processing time",
            labelnames=["endpoint"],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0],
        )

        # running count of detected anomalies by confidence level
        self._anomaly_count = Counter(
            "inference_anomaly_count_total",
            "Total anomalies detected",
            labelnames=["confidence"],
        )

        # errors broken down by type and endpoint
        self._error_count = Counter(
            "inference_error_count_total",
            "Total errors by type",
            labelnames=["error_type", "endpoint"],
        )

        # total predictions, split by result
        self._predictions_total = Counter(
            "inference_predictions_total",
            "Total predictions made",
            labelnames=["result"],
        )

        # last model load time (useful for alerting on slow loads)
        self._model_load_time = Gauge(
            "inference_model_load_seconds",
            "Time to load the ML model",
            labelnames=["version"],
        )

        # how many requests are in-flight right now
        self._active_requests = Gauge(
            "inference_active_requests",
            "Currently processing requests",
        )

    def record_prediction(self, result: PredictionResult, endpoint: str = "/predict") -> None:
        """Track latency, result type, and anomaly confidence."""
        self._request_latency.labels(endpoint=endpoint).observe(
            result.prediction_time_ms / 1000.0
        )

        result_label = "anomaly" if result.is_anomaly else "normal"
        self._predictions_total.labels(result=result_label).inc()

        if result.is_anomaly:
            self._anomaly_count.labels(confidence=result.confidence).inc()

    def record_error(self, error_type: str, endpoint: str = "/predict") -> None:
        self._error_count.labels(error_type=error_type, endpoint=endpoint).inc()

    def record_model_load(self, load_time_seconds: float, version: str) -> None:
        self._model_load_time.labels(version=version).set(load_time_seconds)

    def increment_active_requests(self) -> None:
        self._active_requests.inc()

    def decrement_active_requests(self) -> None:
        self._active_requests.dec()
