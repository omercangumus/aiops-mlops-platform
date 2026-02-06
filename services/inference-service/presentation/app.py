"""
FastAPI application setup.

Separate from routes.py so each has one job:
- routes.py defines the HTTP handlers
- this file creates and configures the FastAPI app
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from prometheus_client import make_asgi_app

from presentation.dependencies import (
    get_model_management_service,
    MODEL_FILENAME,
)
from presentation.routes import router

logger = logging.getLogger("presentation.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup and shutdown hooks for the app.

    On startup we try to load the model. If it's not available yet
    (maybe training hasn't run), we start anyway — the /predict endpoint
    will just return an error until a model is loaded via /reload.
    """
    logger.info("=" * 60)
    logger.info("Starting inference service")
    logger.info("=" * 60)

    try:
        model_service = get_model_management_service()
        model_service.load_model(MODEL_FILENAME)
        logger.info("Model loaded at startup")
    except Exception as e:
        logger.warning(
            f"No model available at startup: {e}. "
            f"Service will start but predictions will fail until a model is loaded."
        )

    yield

    logger.info("Shutting down inference service")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Using a factory function so tests can get a fresh app instance
    without any shared state from previous tests.
    """
    app = FastAPI(
        title="AIOps Inference Service",
        description=(
            "Anomaly detection API for e-commerce order monitoring. "
            "Built with Clean Architecture and SOLID principles."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )

    app.include_router(router)

    # prometheus metrics live at /metrics
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    logger.info("FastAPI app created")
    return app
