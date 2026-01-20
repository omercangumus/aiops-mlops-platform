"""
Data Generator Service — cloud-order-system
=============================================

ARCHITECTURAL DECISION: Why a separate data-generator microservice?
In production AIOps, the data pipeline and the inference pipeline must be
decoupled. This allows independent scaling — you can generate/collect logs
at a different rate than you serve predictions. It also mirrors real-world
setups where log sources (order service, payment service) are distinct from
ML consumers.

DESIGN: Structured JSON Logging
We use structured JSON logs instead of plain text because:
1. They are machine-parseable — critical for downstream ML feature extraction.
2. They integrate natively with log aggregators (ELK, CloudWatch, Datadog).
3. Each log entry is self-contained with all context fields.

ANOMALY INJECTION:
We deliberately inject anomalous patterns (latency spikes, abnormal order
amounts) at a configurable rate. This gives the Isolation Forest training
pipeline both normal and anomalous samples to learn from.
"""

import json
import logging
import os
import random
import sys
import time
import uuid
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Configuration via environment variables (12-factor app principle)
# In production, these would come from a ConfigMap, SSM Parameter Store,
# or similar configuration management system.
# ---------------------------------------------------------------------------
LOG_RATE = float(os.getenv("LOG_RATE", "1.0"))          # Logs per second
ANOMALY_RATE = float(os.getenv("ANOMALY_RATE", "0.05")) # 5% anomaly injection
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "/data/logs")       # Where to write log files
LOG_TO_STDOUT = os.getenv("LOG_TO_STDOUT", "true").lower() == "true"

# ---------------------------------------------------------------------------
# Structured JSON Logger Setup
# We configure Python's built-in logging with a custom JSON formatter.
# DECISION: Using stdlib logging + custom formatter instead of structlog
# because it keeps dependencies minimal and is universally understood.
# ---------------------------------------------------------------------------


class JSONFormatter(logging.Formatter):
    """
    Custom JSON formatter that outputs each log record as a single JSON line.

    WHY CUSTOM FORMATTER?
    python-json-logger is great, but for a teaching project we want to show
    exactly how structured logging works under the hood. In production you'd
    likely use python-json-logger or structlog for more features.
    """

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Merge any extra fields passed via the `extra` kwarg
        if hasattr(record, "event_data"):
            log_data.update(record.event_data)
        return json.dumps(log_data)


def setup_logger(name: str = "data-generator") -> logging.Logger:
    """Configure and return a JSON-formatted logger."""
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)

    return logger


# ---------------------------------------------------------------------------
# Log Event Generators
# Each function simulates a specific type of e-commerce event.
# DESIGN PRINCIPLE: Keep generators stateless and pure — they take
# parameters and return a dict. This makes them easy to test and compose.
# ---------------------------------------------------------------------------

# Realistic product catalog for order simulation
PRODUCTS = [
    {"name": "Wireless Headphones", "base_price": 79.99},
    {"name": "USB-C Hub", "base_price": 45.00},
    {"name": "Mechanical Keyboard", "base_price": 129.99},
    {"name": "4K Monitor", "base_price": 499.99},
    {"name": "Laptop Stand", "base_price": 35.00},
    {"name": "Webcam HD", "base_price": 89.99},
    {"name": "Mouse Pad XL", "base_price": 19.99},
    {"name": "SSD 1TB", "base_price": 109.99},
    {"name": "RAM 16GB Kit", "base_price": 64.99},
    {"name": "Power Bank 20K", "base_price": 39.99},
]

# Possible order statuses reflecting a real order lifecycle
ORDER_STATUSES = ["placed", "payment_processing", "payment_completed",
                  "shipped", "delivered", "cancelled", "refunded"]

# Simulated service endpoints that would exist in a real microservice arch
SERVICE_ENDPOINTS = [
    "/api/v1/orders", "/api/v1/payments", "/api/v1/inventory",
    "/api/v1/shipping", "/api/v1/users", "/api/v1/notifications",
]


def generate_normal_order_event() -> dict:
    """
    Generate a normal order event with realistic field values.

    FEATURE ENGINEERING NOTE:
    The fields we generate here (latency_ms, order_amount, quantity)
    will become features for the Isolation Forest model. We keep
    them within 'normal' ranges so the model learns the baseline.
    """
    product = random.choice(PRODUCTS)
    quantity = random.randint(1, 5)

    return {
        "event_type": "order_event",
        "order_id": str(uuid.uuid4()),
        "product": product["name"],
        "quantity": quantity,
        "order_amount": round(product["base_price"] * quantity, 2),
        "status": random.choice(ORDER_STATUSES),
        "endpoint": random.choice(SERVICE_ENDPOINTS),
        "http_status": random.choices([200, 201, 204], weights=[70, 20, 10])[0],
        "latency_ms": round(random.gauss(150, 30), 2),  # Normal: ~150ms ± 30ms
        "user_id": f"user_{random.randint(1000, 9999)}",
        "region": random.choice(["us-east-1", "eu-west-1", "ap-southeast-1"]),
        "is_anomaly": False,
    }


def generate_anomalous_event() -> dict:
    """
    Generate an anomalous event that deviates from normal patterns.

    ANOMALY TYPES (matching what Isolation Forest should detect):
    1. Latency spike — response time 5-20x normal
    2. Abnormal order amount — unrealistically high values
    3. Error burst — 5xx HTTP status codes
    4. Unusual quantity — bulk orders that deviate from normal patterns

    WHY MULTIPLE ANOMALY TYPES?
    Real-world anomalies are diverse. Training on multiple anomaly patterns
    makes the model more robust. Isolation Forest is particularly good at
    detecting these because it isolates outliers in feature space without
    needing labeled anomaly types.
    """
    anomaly_type = random.choice(["latency_spike", "amount_spike",
                                   "error_burst", "quantity_spike"])
    product = random.choice(PRODUCTS)

    event = {
        "event_type": "order_event",
        "order_id": str(uuid.uuid4()),
        "product": product["name"],
        "endpoint": random.choice(SERVICE_ENDPOINTS),
        "user_id": f"user_{random.randint(1000, 9999)}",
        "region": random.choice(["us-east-1", "eu-west-1", "ap-southeast-1"]),
        "is_anomaly": True,
        "anomaly_type": anomaly_type,
    }

    if anomaly_type == "latency_spike":
        # Latency 5-20x higher than normal (750ms - 3000ms)
        event["latency_ms"] = round(random.uniform(750, 3000), 2)
        event["quantity"] = random.randint(1, 3)
        event["order_amount"] = round(product["base_price"] * event["quantity"], 2)
        event["http_status"] = random.choice([200, 504, 503])
        event["status"] = random.choice(ORDER_STATUSES)

    elif anomaly_type == "amount_spike":
        # Order amount 10-50x higher than normal product price
        event["quantity"] = random.randint(50, 200)
        event["order_amount"] = round(product["base_price"] * event["quantity"], 2)
        event["latency_ms"] = round(random.gauss(200, 50), 2)
        event["http_status"] = 200
        event["status"] = "placed"

    elif anomaly_type == "error_burst":
        # Server errors with elevated latency
        event["latency_ms"] = round(random.uniform(500, 2000), 2)
        event["quantity"] = random.randint(1, 3)
        event["order_amount"] = round(product["base_price"] * event["quantity"], 2)
        event["http_status"] = random.choice([500, 502, 503, 504])
        event["status"] = "cancelled"

    elif anomaly_type == "quantity_spike":
        # Abnormally large quantity
        event["quantity"] = random.randint(100, 500)
        event["order_amount"] = round(product["base_price"] * event["quantity"], 2)
        event["latency_ms"] = round(random.gauss(180, 40), 2)
        event["http_status"] = 200
        event["status"] = "placed"

    return event


def generate_system_metric_event() -> dict:
    """
    Generate system-level metrics (CPU, memory, disk) to enrich the log stream.

    WHY SYSTEM METRICS?
    In AIOps, correlating application-level events (orders) with
    infrastructure metrics (CPU, memory) helps identify root causes.
    A latency spike might correlate with high CPU usage, for example.
    """
    return {
        "event_type": "system_metric",
        "metric_id": str(uuid.uuid4()),
        "hostname": f"node-{random.randint(1, 5)}",
        "cpu_percent": round(random.gauss(45, 15), 2),
        "memory_percent": round(random.gauss(60, 10), 2),
        "disk_io_mbps": round(random.gauss(50, 20), 2),
        "network_rx_mbps": round(random.gauss(100, 30), 2),
        "network_tx_mbps": round(random.gauss(80, 25), 2),
        "active_connections": random.randint(50, 500),
        "is_anomaly": False,
    }


# ---------------------------------------------------------------------------
# File Writer
# DECISION: Write logs to files in addition to stdout. This enables:
# 1. The training pipeline to read historical logs from disk
# 2. Containerized log collection via mounted volumes
# 3. Offline analysis and debugging
# ---------------------------------------------------------------------------

def write_log_to_file(event: dict, output_dir: str) -> None:
    """
    Append a log event to a date-partitioned file.

    FILE NAMING: logs_YYYY-MM-DD.jsonl
    Using JSON Lines (.jsonl) format because:
    - One JSON object per line = easy to parse line-by-line
    - Append-friendly = no need to load entire file into memory
    - Industry standard for log files and data pipelines
    """
    os.makedirs(output_dir, exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    filepath = os.path.join(output_dir, f"logs_{date_str}.jsonl")

    with open(filepath, "a", encoding="utf-8") as f:
        f.write(json.dumps(event) + "\n")


# ---------------------------------------------------------------------------
# Main Loop
# ---------------------------------------------------------------------------

def main():
    """
    Main event loop that continuously generates and emits log events.

    PRODUCTION CONSIDERATIONS:
    - In a real system, this would be replaced by actual application logs
    - The loop includes a sleep interval to control log generation rate
    - Graceful shutdown is handled via KeyboardInterrupt
    - Each event gets a unique ID for traceability across systems
    """
    logger = setup_logger()

    logger.info(
        "Data generator starting",
        extra={"event_data": {
            "log_rate": LOG_RATE,
            "anomaly_rate": ANOMALY_RATE,
            "output_dir": OUTPUT_DIR,
            "log_to_stdout": LOG_TO_STDOUT,
        }}
    )

    event_count = 0

    try:
        while True:
            # Decide event type: 80% order events, 20% system metrics
            if random.random() < 0.8:
                # Within order events, inject anomalies at the configured rate
                if random.random() < ANOMALY_RATE:
                    event = generate_anomalous_event()
                else:
                    event = generate_normal_order_event()
            else:
                event = generate_system_metric_event()

            # Add metadata common to all events
            event["event_id"] = str(uuid.uuid4())
            event["timestamp"] = datetime.now(timezone.utc).isoformat()
            event["service"] = "data-generator"
            event["version"] = "1.0.0"

            # Write to file for training pipeline consumption
            write_log_to_file(event, OUTPUT_DIR)

            # Also log to stdout for container log collection
            if LOG_TO_STDOUT:
                logger.info(
                    f"Generated {event.get('event_type', 'unknown')} event",
                    extra={"event_data": event}
                )

            event_count += 1

            # Periodic summary every 100 events
            if event_count % 100 == 0:
                logger.info(
                    f"Generated {event_count} events so far",
                    extra={"event_data": {
                        "total_events": event_count,
                        "anomaly_rate": ANOMALY_RATE,
                    }}
                )

            # Control generation rate
            time.sleep(1.0 / LOG_RATE)

    except KeyboardInterrupt:
        logger.info(
            "Data generator shutting down gracefully",
            extra={"event_data": {"total_events": event_count}}
        )
        sys.exit(0)


if __name__ == "__main__":
    main()
