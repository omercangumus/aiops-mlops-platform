"""
Prediction service — the main use case of our application.

This is where the "predict whether an event is anomalous" workflow lives.
It coordinates between the detector and the metrics tracker, but it doesn't
know anything about HTTP, S3, or sklearn. It only talks to the abstract
interfaces defined in the domain layer.

The constructor takes interfaces, not concrete classes. So in production
we inject IsolationForestDetector + PrometheusTracker, but in tests we
can inject simple mocks. The service code is exactly the same either way.
"""

import logging
from typing import Optional

from domain.entities import (
    BatchPredictionResult,
    PredictionRequest,
    PredictionResult,
)
from domain.exceptions import DomainError, PredictionError
from domain.interfaces import AnomalyDetector, MetricsTracker

logger = logging.getLogger("application.prediction_service")


class PredictionService:
    """
    Orchestrates the anomaly prediction workflow.

    Takes an AnomalyDetector and a MetricsTracker through the constructor.
    Doesn't care which concrete implementations they are — that's decided
    in the dependency injection container (presentation/dependencies.py).
    """

    def __init__(
        self,
        detector: AnomalyDetector,
        metrics_tracker: MetricsTracker,
    ):
        self._detector = detector
        self._metrics = metrics_tracker

    def predict(self, request: PredictionRequest) -> PredictionResult:
        """
        Predict whether a single event is anomalous.

        Pretty straightforward flow: bump the active request count,
        ask the detector for a prediction, record it in metrics,
        and return the result. If anything goes wrong, we make sure
        to track the error and clean up the active request gauge.
        """
        self._metrics.increment_active_requests()

        try:
            result = self._detector.predict(request)
            self._metrics.record_prediction(result, endpoint="/predict")

            logger.info(
                f"Prediction: {'ANOMALY' if result.is_anomaly else 'NORMAL'} "
                f"(score={result.anomaly_score:.4f}, "
                f"confidence={result.confidence})"
            )

            return result

        except DomainError:
            self._metrics.record_error("prediction_error", "/predict")
            raise

        except Exception as e:
            # wrap unexpected errors so the presentation layer
            # only ever deals with our domain exception types
            self._metrics.record_error("unexpected_error", "/predict")
            logger.error(f"Unexpected prediction error: {e}", exc_info=True)
            raise PredictionError(
                reason=str(e),
                request_data=request.to_feature_dict(),
            )

        finally:
            self._metrics.decrement_active_requests()

    def predict_batch(
        self, requests: list[PredictionRequest]
    ) -> BatchPredictionResult:
        """
        Predict a batch of events at once.

        We delegate to detector.predict_batch() instead of looping
        predict() because numpy vectorization is 10-100x faster than
        calling predict one at a time in a python loop.
        """
        self._metrics.increment_active_requests()

        try:
            results = self._detector.predict_batch(requests)

            for result in results:
                self._metrics.record_prediction(result, endpoint="/predict/batch")

            anomaly_count = sum(1 for r in results if r.is_anomaly)

            return BatchPredictionResult(
                predictions=results,
                total=len(results),
                anomaly_count=anomaly_count,
                normal_count=len(results) - anomaly_count,
            )

        except Exception as e:
            self._metrics.record_error("batch_prediction_error", "/predict/batch")
            logger.error(f"Batch prediction failed: {e}", exc_info=True)
            raise PredictionError(reason=str(e))

        finally:
            self._metrics.decrement_active_requests()
