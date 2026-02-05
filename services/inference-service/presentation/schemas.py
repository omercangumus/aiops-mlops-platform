"""
Pydantic schemas for API request/response validation.

These are separate from the domain entities on purpose. Domain entities
are plain dataclasses, framework-free. These Pydantic models handle
HTTP-specific stuff like field descriptions, validation constraints,
Swagger example values, etc.

The route handlers convert between these and the domain entities.
"""

from pydantic import BaseModel, Field


class PredictionRequestSchema(BaseModel):
    """Input for the prediction endpoint."""
    latency_ms: float = Field(
        ..., ge=0, description="HTTP request latency in milliseconds",
        examples=[150.0],
    )
    order_amount: float = Field(
        ..., ge=0, description="Order total in USD",
        examples=[79.99],
    )
    quantity: int = Field(
        ..., ge=0, description="Number of items",
        examples=[2],
    )
    http_status: int = Field(
        ..., ge=100, le=599, description="HTTP response status code",
        examples=[200],
    )
    hour_of_day: int | None = Field(
        None, ge=0, le=23,
        description="Hour of day (0-23), auto-detected if omitted",
        examples=[14],
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "latency_ms": 150.0,
                    "order_amount": 79.99,
                    "quantity": 2,
                    "http_status": 200,
                    "hour_of_day": 14,
                }
            ]
        }
    }


class BatchPredictionRequestSchema(BaseModel):
    """Input for the batch prediction endpoint."""
    events: list[PredictionRequestSchema] = Field(
        ..., min_length=1, max_length=1000,
        description="List of events to predict (max 1000)",
    )


class PredictionResponseSchema(BaseModel):
    """Output for a single prediction."""
    is_anomaly: bool
    anomaly_score: float
    confidence: str
    model_version: str
    prediction_time_ms: float
    timestamp: str


class BatchPredictionResponseSchema(BaseModel):
    """Output for batch predictions with summary stats."""
    predictions: list[PredictionResponseSchema]
    total: int
    anomaly_count: int
    normal_count: int


class HealthResponseSchema(BaseModel):
    status: str
    model_loaded: bool
    model_version: str
    uptime_seconds: float


class ReloadResponseSchema(BaseModel):
    status: str
    model_version: str
    message: str


class ErrorResponseSchema(BaseModel):
    error: str
    detail: str
    status_code: int
