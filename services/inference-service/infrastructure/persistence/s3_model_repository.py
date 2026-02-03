"""
S3 model repository — loads and saves models from Amazon S3.

This is the same interface as the local repository, just backed by S3.
The application layer doesn't know (or care) which one it's talking to.

I lazily initialize the boto3 client so the class can be instantiated
without AWS credentials configured. Useful for tests and local dev
where S3 might not be available.
"""

import logging
import os
import time
from typing import Optional

import joblib

from domain.exceptions import ModelLoadError, ModelNotFoundError, ModelSaveError
from domain.interfaces import ModelRepository

logger = logging.getLogger("infrastructure.persistence.s3_repository")


class S3ModelRepository(ModelRepository):
    """
    Reads and writes model files in S3.
    Used in production for durable, cross-service model storage.
    """

    def __init__(
        self,
        bucket_name: str,
        prefix: str = "models/",
        local_cache_dir: str = "/tmp/model_cache",
        max_retries: int = 3,
    ):
        self._bucket = bucket_name
        self._prefix = prefix
        self._cache_dir = local_cache_dir
        self._max_retries = max_retries
        self._s3_client = None

        os.makedirs(local_cache_dir, exist_ok=True)

    def _get_client(self):
        """Lazy-init the S3 client so we don't fail if AWS isn't configured."""
        if self._s3_client is None:
            import boto3
            self._s3_client = boto3.client("s3")
        return self._s3_client

    def load_model(self, model_name: str = "model_latest.pkl") -> dict:
        """
        Download the model from S3 to a local cache dir, then load it.

        We download first because joblib.load() needs a local file.
        The cache dir means repeated loads of the same version don't
        re-download from S3 every time.
        """
        s3_key = f"{self._prefix}{model_name}"
        local_path = os.path.join(self._cache_dir, model_name)

        for attempt in range(self._max_retries):
            try:
                logger.info(
                    f"Downloading model from s3://{self._bucket}/{s3_key} "
                    f"(attempt {attempt + 1}/{self._max_retries})"
                )

                client = self._get_client()
                start_time = time.time()
                client.download_file(self._bucket, s3_key, local_path)
                download_time = time.time() - start_time

                model_bundle = joblib.load(local_path)
                logger.info(
                    f"Model loaded from S3 in {download_time:.3f}s — "
                    f"version: {model_bundle.get('version', 'unknown')}"
                )
                return model_bundle

            except ImportError:
                raise ModelLoadError(model_name, "boto3 is not installed")
            except Exception as e:
                error_msg = str(e)

                # don't retry if it's a credentials or 404 problem
                if "NoCredentialsError" in type(e).__name__:
                    raise ModelNotFoundError(
                        model_name,
                        searched_locations=[f"s3://{self._bucket}/{s3_key} (no credentials)"],
                    )
                if "404" in error_msg or "NoSuchKey" in error_msg:
                    raise ModelNotFoundError(
                        model_name,
                        searched_locations=[f"s3://{self._bucket}/{s3_key}"],
                    )

                logger.warning(f"S3 download attempt {attempt + 1} failed: {e}")
                if attempt < self._max_retries - 1:
                    wait = 2 ** attempt
                    logger.info(f"Retrying in {wait}s...")
                    time.sleep(wait)
                else:
                    raise ModelLoadError(
                        model_name,
                        f"All {self._max_retries} download attempts failed: {error_msg}",
                    )

        raise ModelNotFoundError(model_name, [f"s3://{self._bucket}/{s3_key}"])

    def save_model(self, model_bundle: dict, model_name: str) -> str:
        """Save locally first, then upload to S3 with server-side encryption."""
        local_path = os.path.join(self._cache_dir, model_name)
        s3_key = f"{self._prefix}{model_name}"

        try:
            joblib.dump(model_bundle, local_path)

            client = self._get_client()
            client.upload_file(
                local_path, self._bucket, s3_key,
                ExtraArgs={"ServerSideEncryption": "AES256"},
            )

            s3_uri = f"s3://{self._bucket}/{s3_key}"
            logger.info(f"Model uploaded to {s3_uri}")
            return s3_uri

        except Exception as e:
            raise ModelSaveError(model_name, "s3", str(e))

    def list_models(self) -> list[str]:
        """List all .pkl files under our S3 prefix."""
        try:
            client = self._get_client()
            response = client.list_objects_v2(
                Bucket=self._bucket, Prefix=self._prefix
            )

            if "Contents" not in response:
                return []

            return [
                obj["Key"].replace(self._prefix, "")
                for obj in response["Contents"]
                if obj["Key"].endswith(".pkl")
            ]
        except Exception as e:
            logger.warning(f"Failed to list S3 models: {e}")
            return []

    def model_exists(self, model_name: str) -> bool:
        s3_key = f"{self._prefix}{model_name}"
        try:
            client = self._get_client()
            client.head_object(Bucket=self._bucket, Key=s3_key)
            return True
        except Exception:
            return False
