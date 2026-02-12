"""
ML training pipeline for anomaly detection.

Trains an Isolation Forest model on e-commerce order logs and saves it
in a format the inference service can pick up.

The key integration point is the model bundle format — the saved dict
must match what the ModelFactory in the inference service expects:
  - model: the trained sklearn model
  - scaler: the fitted StandardScaler
  - feature_columns: list of feature names in training order
  - version: timestamp-based version string
  - model_type: tells the factory which detector class to use

If you change the features here, update the detector's feature handling too.
"""

import glob
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("training_pipeline")

# config from environment — keeps things 12-factor compliant
DATA_DIR = os.getenv("DATA_DIR", "/data/logs")
MODEL_DIR = os.getenv("MODEL_DIR", "/app/models")
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_PREFIX = os.getenv("S3_PREFIX", "models/")

# hyperparameters — tune these via env vars for experimentation
N_ESTIMATORS = int(os.getenv("N_ESTIMATORS", "100"))
CONTAMINATION = float(os.getenv("CONTAMINATION", "0.05"))
RANDOM_STATE = int(os.getenv("RANDOM_STATE", "42"))

# these must match what the inference service expects
FEATURE_COLUMNS = ["latency_ms", "order_amount", "quantity", "http_status", "hour_of_day"]


def load_logs(data_dir: str) -> pd.DataFrame:
    """
    Load JSONL log files and filter for order events.

    We get a mix of event types from the data generator but only
    order events have the features we need for anomaly detection.
    """
    logger.info(f"Loading logs from: {data_dir}")
    log_files = glob.glob(os.path.join(data_dir, "*.jsonl"))

    if not log_files:
        logger.error(f"No .jsonl files found in {data_dir}")
        sys.exit(1)

    records = []
    for filepath in log_files:
        logger.info(f"Reading: {filepath}")
        with open(filepath, "r") as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    if record.get("event_type") == "order_event":
                        records.append(record)
                except json.JSONDecodeError:
                    continue

    if not records:
        logger.error("No order events found in log files")
        sys.exit(1)

    df = pd.DataFrame(records)
    logger.info(f"Loaded {len(df)} order events from {len(log_files)} files")
    return df


def extract_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Pull out numerical features we can feed to Isolation Forest.

    Why these specific features:
    - latency_ms: spikes mean system stress or possible attacks
    - order_amount: unusual amounts might indicate fraud
    - quantity: bulk orders could be bots
    - http_status: error codes show system problems
    - hour_of_day: activity at unusual hours is suspicious
    """
    features = pd.DataFrame()

    features["latency_ms"] = pd.to_numeric(df.get("latency_ms", 0), errors="coerce").fillna(0)
    features["order_amount"] = pd.to_numeric(df.get("order_amount", 0), errors="coerce").fillna(0)
    features["quantity"] = pd.to_numeric(df.get("quantity", 0), errors="coerce").fillna(0)
    features["http_status"] = pd.to_numeric(df.get("http_status", 200), errors="coerce").fillna(200)

    if "timestamp" in df.columns:
        features["hour_of_day"] = pd.to_datetime(df["timestamp"], errors="coerce").dt.hour.fillna(12)
    else:
        features["hour_of_day"] = 12

    logger.info(f"Extracted {len(FEATURE_COLUMNS)} features, shape: {features.shape}")
    return features[FEATURE_COLUMNS]


def train_model(features: pd.DataFrame) -> tuple:
    """
    Train an Isolation Forest model with StandardScaler preprocessing.

    Isolation Forest is great for this use case because:
    - unsupervised (no labeled data needed)
    - fast to train and predict
    - handles high-dimensional data well
    - gives interpretable anomaly scores

    We scale features first because even though tree-based methods
    technically don't need it, the score interpretation works better
    when features are on similar scales.
    """
    logger.info(f"Training with n_estimators={N_ESTIMATORS}, contamination={CONTAMINATION}")

    scaler = StandardScaler()
    scaled_features = scaler.fit_transform(features)

    model = IsolationForest(
        n_estimators=N_ESTIMATORS,
        contamination=CONTAMINATION,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )

    start_time = time.time()
    model.fit(scaled_features)
    train_time = time.time() - start_time

    predictions = model.predict(scaled_features)
    anomaly_count = (predictions == -1).sum()
    anomaly_pct = anomaly_count / len(predictions) * 100

    logger.info(f"Trained in {train_time:.2f}s on {len(features)} samples")
    logger.info(f"Detected {anomaly_count} anomalies ({anomaly_pct:.1f}%)")

    return model, scaler


def save_model_bundle(model, scaler, version: str) -> str:
    """
    Save the model as a bundle dict that the inference service can load.

    We save both a versioned copy (for rollback) and a "latest" copy
    (for the inference service to pick up automatically).
    """
    model_bundle = {
        "model": model,
        "scaler": scaler,
        "feature_columns": FEATURE_COLUMNS,
        "version": version,
        "model_type": "isolation_forest",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "hyperparameters": {
            "n_estimators": N_ESTIMATORS,
            "contamination": CONTAMINATION,
            "random_state": RANDOM_STATE,
        },
    }

    os.makedirs(MODEL_DIR, exist_ok=True)

    versioned_name = f"model_v{version}.pkl"
    versioned_path = os.path.join(MODEL_DIR, versioned_name)
    joblib.dump(model_bundle, versioned_path)
    logger.info(f"Saved versioned model: {versioned_path}")

    latest_path = os.path.join(MODEL_DIR, "model_latest.pkl")
    joblib.dump(model_bundle, latest_path)
    logger.info(f"Saved latest: {latest_path}")

    if S3_BUCKET:
        _upload_to_s3(versioned_path, versioned_name)
        _upload_to_s3(latest_path, "model_latest.pkl")

    return versioned_path


def _upload_to_s3(local_path: str, model_name: str, max_retries: int = 3) -> None:
    """Upload a model file to S3 with basic retry logic."""
    import boto3
    from botocore.exceptions import ClientError

    s3_key = f"{S3_PREFIX}{model_name}"
    client = boto3.client("s3")

    for attempt in range(max_retries):
        try:
            client.upload_file(
                local_path, S3_BUCKET, s3_key,
                ExtraArgs={"ServerSideEncryption": "AES256"},
            )
            logger.info(f"Uploaded to s3://{S3_BUCKET}/{s3_key}")
            return
        except ClientError as e:
            logger.warning(f"S3 upload attempt {attempt + 1} failed: {e}")
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)
            else:
                logger.error(f"All S3 upload attempts failed for {model_name}")


def main():
    """Run the full training pipeline: load → extract → train → save."""
    logger.info("=" * 60)
    logger.info("Starting ML training pipeline")
    logger.info("=" * 60)

    version = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")

    df = load_logs(DATA_DIR)
    features = extract_features(df)
    model, scaler = train_model(features)
    model_path = save_model_bundle(model, scaler, version)

    logger.info("=" * 60)
    logger.info(f"Training complete — model: {model_path}")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
