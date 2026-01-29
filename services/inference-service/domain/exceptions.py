"""
Custom exceptions for the domain layer.

Each exception type represents a specific failure mode, so the
application layer can handle them precisely:

    try:
        model = repo.load_model()
    except ModelNotFoundError:
        # try a different repo or return a helpful 404
    except ModelLoadError:
        # file exists but is corrupt — alert on-call

We could've used Python's built-in exceptions, but they're too generic.
FileNotFoundError doesn't tell you whether the missing file is a model
or a config file. These domain exceptions make the intent clear.
"""


class DomainError(Exception):
    """Base class for all our domain errors."""

    def __init__(self, message: str, details: dict = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ModelNotFoundError(DomainError):
    """The model we're looking for doesn't exist anywhere."""

    def __init__(self, model_name: str, searched_locations: list = None):
        super().__init__(
            f"Model '{model_name}' not found",
            details={
                "model_name": model_name,
                "searched_locations": searched_locations or [],
            }
        )


class ModelLoadError(DomainError):
    """Model file exists but we can't load it (corrupt, wrong version, etc.)."""

    def __init__(self, model_name: str, reason: str):
        super().__init__(
            f"Failed to load model '{model_name}': {reason}",
            details={"model_name": model_name, "reason": reason}
        )


class ModelSaveError(DomainError):
    """Couldn't save the model to storage."""

    def __init__(self, model_name: str, storage: str, reason: str):
        super().__init__(
            f"Failed to save model '{model_name}' to {storage}: {reason}",
            details={"model_name": model_name, "storage": storage, "reason": reason}
        )


class PredictionError(DomainError):
    """Something went wrong during the actual prediction step."""

    def __init__(self, reason: str, request_data: dict = None):
        super().__init__(
            f"Prediction failed: {reason}",
            details={"reason": reason, "request_data": request_data or {}}
        )


class InvalidFeatureError(DomainError):
    """Input features don't match what the model expects."""

    def __init__(self, expected: list, received: list):
        super().__init__(
            f"Feature mismatch: expected {expected}, received {received}",
            details={"expected": expected, "received": received}
        )
