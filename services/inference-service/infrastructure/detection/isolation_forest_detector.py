"""
Isolation Forest detector — our main anomaly detection algorithm.

This is the Strategy pattern in action. The PredictionService doesn't
know or care that we're using Isolation Forest — it just calls
detector.predict(). Tomorrow we could swap this for an Autoencoder
by creating a new class that implements AnomalyDetector.

Since this is in the infrastructure layer, we're free to import
heavy libraries like sklearn and numpy here. The domain and application
layers never touch these directly.
"""

import logging
import time
from datetime import datetime, timezone

import numpy as np

from domain.entities import ModelMetadata, PredictionRequest, PredictionResult
from domain.exceptions import PredictionError
from domain.interfaces import AnomalyDetector

logger = logging.getLogger("infrastructure.detection.isolation_forest")


class IsolationForestDetector(AnomalyDetector):
    """
    Anomaly detection using sklearn's Isolation Forest.

    Receives a pre-loaded model and scaler through the constructor.
    We don't load anything ourselves — that's the repository's job.
    This keeps the class focused on one thing: running predictions.
    """

    def __init__(self, model, scaler, feature_columns: list[str], version: str):
        self._model = model
        self._scaler = scaler
        self._feature_columns = feature_columns
        self._version = version
        self._metadata = ModelMetadata(
            version=version,
            trained_at=datetime.now(timezone.utc).isoformat(),
            feature_columns=feature_columns,
            is_loaded=True,
        )

    def predict(self, request: PredictionRequest) -> PredictionResult:
        """
        Score a single event for anomalies.

        The key thing here is that we use the SAME scaler from training.
        If we created a fresh scaler, the distributions would be different
        and the model would give garbage results. That's a really common
        deployment bug, so we bundle the scaler with the model to avoid it.
        """
        start_time = time.time()

        try:
            feature_dict = request.to_feature_dict()

            # build the feature vector in the exact same order as training
            feature_values = [
                feature_dict.get(col, 0) for col in self._feature_columns
            ]
            features = np.array(feature_values).reshape(1, -1)

            scaled_features = self._scaler.transform(features)

            prediction = self._model.predict(scaled_features)[0]
            anomaly_score = float(self._model.decision_function(scaled_features)[0])

            is_anomaly = prediction == -1
            confidence = self._score_to_confidence(anomaly_score)
            pred_time_ms = (time.time() - start_time) * 1000

            return PredictionResult(
                is_anomaly=is_anomaly,
                anomaly_score=round(anomaly_score, 6),
                confidence=confidence,
                model_version=self._version,
                prediction_time_ms=round(pred_time_ms, 3),
                timestamp=datetime.now(timezone.utc).isoformat(),
            )

        except Exception as e:
            raise PredictionError(
                reason=f"IsolationForest prediction failed: {str(e)}",
                request_data=request.to_feature_dict(),
            )

    def predict_batch(self, requests: list[PredictionRequest]) -> list[PredictionResult]:
        """
        Vectorized batch prediction — way faster than looping predict().

        Numpy processes arrays in C under the hood, so one call with
        1000 rows is roughly 50x faster than 1000 individual calls.
        """
        start_time = time.time()

        try:
            feature_matrix = []
            for req in requests:
                feature_dict = req.to_feature_dict()
                row = [feature_dict.get(col, 0) for col in self._feature_columns]
                feature_matrix.append(row)

            features = np.array(feature_matrix)
            scaled = self._scaler.transform(features)

            predictions = self._model.predict(scaled)
            scores = self._model.decision_function(scaled)

            total_time_ms = (time.time() - start_time) * 1000
            per_item_ms = total_time_ms / len(requests)

            results = []
            for i, req in enumerate(requests):
                is_anomaly = predictions[i] == -1
                score = float(scores[i])
                results.append(PredictionResult(
                    is_anomaly=is_anomaly,
                    anomaly_score=round(score, 6),
                    confidence=self._score_to_confidence(score),
                    model_version=self._version,
                    prediction_time_ms=round(per_item_ms, 3),
                    timestamp=datetime.now(timezone.utc).isoformat(),
                ))

            return results

        except Exception as e:
            raise PredictionError(reason=f"Batch prediction failed: {str(e)}")

    def get_model_metadata(self) -> ModelMetadata:
        return self._metadata

    @staticmethod
    def _score_to_confidence(anomaly_score: float) -> str:
        """
        Map the raw score to a human-friendly confidence level.

        These thresholds are based on experimentation with our data:
        - Below -0.5 is a pretty strong signal → high confidence
        - Between -0.5 and -0.2 is borderline → medium
        - Above -0.2 is probably fine → low confidence

        In production you'd want to make these configurable and tune
        them based on actual false positive rates.
        """
        if anomaly_score < -0.5:
            return "high"
        elif anomaly_score < -0.2:
            return "medium"
        else:
            return "low"
