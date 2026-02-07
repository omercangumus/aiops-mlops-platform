"""
Entry point for the inference service.

This file does one thing: start the HTTP server.
Everything else is handled by the layered architecture:
- presentation/ for HTTP stuff
- application/ for business logic orchestration
- domain/ for core entities and interfaces
- infrastructure/ for concrete implementations
"""

import logging
import sys
import os

import uvicorn

# make sure our package structure is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from presentation.app import create_app

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
