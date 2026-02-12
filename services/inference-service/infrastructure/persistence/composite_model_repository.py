"""
Composite model repository — chains multiple repos with fallback.

The idea: try local first (it's fast), fall back to S3 if not found.
This way, during development models load instantly from disk, and in
production we always have S3 as a reliable backup.

To add a new backend (GCS, Azure Blob, whatever), you just add another
repository to the list. This class doesn't need to change at all —
that's the Open/Closed principle in practice.
"""

import logging

from domain.exceptions import ModelNotFoundError, ModelSaveError
from domain.interfaces import ModelRepository

logger = logging.getLogger("infrastructure.persistence.composite_repository")


class CompositeModelRepository(ModelRepository):
    """
    Wraps multiple repositories and tries them in order.
    Typically: [LocalRepo, S3Repo]
    """

    def __init__(self, repositories: list[ModelRepository]):
        if not repositories:
            raise ValueError("At least one repository must be provided")
        self._repositories = repositories

    def load_model(self, model_name: str = "model_latest.pkl") -> dict:
        """
        Try each repository in order until one returns a model.
        If they all fail, raise an error listing everywhere we looked.
        """
        searched_locations = []

        for repo in self._repositories:
            repo_name = type(repo).__name__
            try:
                logger.info(f"Trying {repo_name} for '{model_name}'")
                model = repo.load_model(model_name)
                logger.info(f"Found model in {repo_name}")
                return model

            except ModelNotFoundError as e:
                searched_locations.extend(e.details.get("searched_locations", [repo_name]))
                logger.info(f"Not in {repo_name}, trying next...")
                continue

            except Exception as e:
                searched_locations.append(f"{repo_name} (error: {str(e)})")
                logger.warning(f"{repo_name} failed: {e}, trying next...")
                continue

        raise ModelNotFoundError(
            model_name=model_name,
            searched_locations=searched_locations,
        )

    def save_model(self, model_bundle: dict, model_name: str) -> str:
        """
        Save to ALL repositories (write-through).

        We want the model in both local and S3 so that local loads are
        fast on the next request, and S3 has a durable copy. If a non-primary
        save fails, we log it but don't fail the overall operation.
        """
        saved_to = []
        errors = []

        for repo in self._repositories:
            repo_name = type(repo).__name__
            try:
                path = repo.save_model(model_bundle, model_name)
                saved_to.append(path)
                logger.info(f"Saved to {repo_name}: {path}")
            except Exception as e:
                errors.append(f"{repo_name}: {str(e)}")
                logger.warning(f"Failed to save to {repo_name}: {e}")

        if not saved_to:
            raise ModelSaveError(
                model_name, "all_repositories",
                f"All saves failed: {'; '.join(errors)}"
            )

        return saved_to[0]

    def list_models(self) -> list[str]:
        """Return models from the first repo that has any."""
        for repo in self._repositories:
            try:
                models = repo.list_models()
                if models:
                    return models
            except Exception:
                continue
        return []

    def model_exists(self, model_name: str) -> bool:
        """Check if the model exists in any of our repositories."""
        return any(repo.model_exists(model_name) for repo in self._repositories)
