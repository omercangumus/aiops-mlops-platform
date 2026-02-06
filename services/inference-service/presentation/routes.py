"""
API routes — thin HTTP handlers.

These handlers do three things and nothing more:
1. Parse HTTP input into Pydantic schemas
2. Convert schemas to domain entities and call the application service
3. Convert domain results back to HTTP response schemas

All business logic is in the application layer. Routes don't import
sklearn, don't talk to S3, don't calculate anomaly scores. They just
translate between HTTP and domain concepts.
"""

import logging
import time

from fastapi import APIRouter, Depends, HTTPException

from application.model_management_service import ModelManagementService
from application.prediction_service import PredictionService
from domain.entities import PredictionRequest
from domain.exceptions import DomainError, ModelNotFoundError

from presentation.dependencies import (
    get_model_management_service,
    get_prediction_service,
)
from presentation.schemas import (
    BatchPredictionRequestSchema,
    BatchPredictionResponseSchema,
    ErrorResponseSchema,
    HealthResponseSchema,
    PredictionRequestSchema,
    PredictionResponseSchema,
    ReloadResponseSchema,
)

logger = logging.getLogger("presentation.routes")

router = APIRouter()
_start_time = time.time()


@router.get("/", summary="Service info", tags=["Operations"])
async def root():
    """Root endpoint — shows service info and available endpoints."""
    return {
        "service": "AIOps Inference Service",
        "version": "2.0.0",
        "docs": "/docs",
        "endpoints": {
            "health": "GET /health",
            "predict": "POST /predict",
            "predict_batch": "POST /predict/batch",
            "reload_model": "POST /reload",
            "metrics": "GET /metrics",
        },
    }


def _to_domain_request(schema: PredictionRequestSchema) -> PredictionRequest:
    """Convert a Pydantic schema to a domain entity."""
    return PredictionRequest(
        latency_ms=schema.latency_ms,
        order_amount=schema.order_amount,
        quantity=schema.quantity,
        http_status=schema.http_status,
        hour_of_day=schema.hour_of_day,
    )


def _to_response_schema(result) -> PredictionResponseSchema:
    """Convert a domain PredictionResult to a response schema."""
    return PredictionResponseSchema(
        is_anomaly=result.is_anomaly,
        anomaly_score=result.anomaly_score,
        confidence=result.confidence,
        model_version=result.model_version,
        prediction_time_ms=result.prediction_time_ms,
        timestamp=result.timestamp,
    )


@router.get(
    "/health",
    response_model=HealthResponseSchema,
    summary="Service health check",
    tags=["Operations"],
)
async def health_check(
    model_service: ModelManagementService = Depends(get_model_management_service),
):
    """Check if the service is up and whether a model is loaded."""
    metadata = model_service.get_current_metadata()

    return HealthResponseSchema(
        status="healthy",
        model_loaded=metadata.is_loaded,
        model_version=metadata.version,
        uptime_seconds=round(time.time() - _start_time, 2),
    )


@router.post(
    "/predict",
    response_model=PredictionResponseSchema,
    responses={400: {"model": ErrorResponseSchema}, 503: {"model": ErrorResponseSchema}},
    summary="Single event anomaly detection",
    tags=["Prediction"],
)
async def predict(
    request: PredictionRequestSchema,
    service: PredictionService = Depends(get_prediction_service),
):
    """
    Predict if a single event is anomalous.

    FastAPI validates the JSON, we convert to a domain entity,
    call the prediction service, and convert the result back.
    """
    try:
        domain_request = _to_domain_request(request)
        result = service.predict(domain_request)
        return _to_response_schema(result)

    except DomainError as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        logger.error(f"Prediction error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/predict/batch",
    response_model=BatchPredictionResponseSchema,
    summary="Batch anomaly detection (up to 1000 events)",
    tags=["Prediction"],
)
async def predict_batch(
    request: BatchPredictionRequestSchema,
    service: PredictionService = Depends(get_prediction_service),
):
    """
    Predict anomalies for a batch of events.
    One batch request is way faster than 1000 individual ones
    because numpy can process arrays in bulk.
    """
    try:
        domain_requests = [_to_domain_request(e) for e in request.events]
        batch_result = service.predict_batch(domain_requests)

        return BatchPredictionResponseSchema(
            predictions=[_to_response_schema(r) for r in batch_result.predictions],
            total=batch_result.total,
            anomaly_count=batch_result.anomaly_count,
            normal_count=batch_result.normal_count,
        )

    except DomainError as e:
        raise HTTPException(status_code=400, detail=e.message)
    except Exception as e:
        logger.error(f"Batch prediction error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post(
    "/reload",
    response_model=ReloadResponseSchema,
    summary="Hot-reload the ML model",
    tags=["Operations"],
)
async def reload_model(
    model_service: ModelManagementService = Depends(get_model_management_service),
):
    """
    Reload the ML model without restarting the service.
    Call this after the training pipeline produces a new model version.
    """
    try:
        metadata = model_service.reload_model()

        return ReloadResponseSchema(
            status="success",
            model_version=metadata.version,
            message=f"Model reloaded — version: {metadata.version}",
        )

    except ModelNotFoundError as e:
        raise HTTPException(status_code=404, detail=e.message)
    except DomainError as e:
        raise HTTPException(status_code=500, detail=e.message)
