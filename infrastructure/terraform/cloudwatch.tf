# =============================================================================
# CloudWatch Alarms — Operational Monitoring
# =============================================================================
#
# ALERTING PHILOSOPHY:
# Good alarms have these properties:
# 1. Actionable — someone can DO something when they fire
# 2. Specific — point to a clear problem
# 3. Tuned — not too sensitive (alert fatigue) or too loose (missed issues)
#
# ALARM TYPES DEFINED HERE:
# 1. CPU Usage > 80% — infrastructure scaling needed
# 2. Error Rate — application health issue
# 3. Anomaly Spike — ML model detecting unusual patterns
#
# SNS TOPIC:
# Alarms publish to an SNS topic, which can deliver notifications via:
# - Email (configured here)
# - SMS, Slack webhook, PagerDuty (configurable)
# - Lambda function (for auto-remediation)
# =============================================================================

# ---- SNS Topic for Alarm Notifications ----
resource "aws_sns_topic" "alarms" {
  name = "${var.project_name}-alarms-${var.environment}"

  tags = {
    Name = "${var.project_name}-alarms-${var.environment}"
  }
}

# Email subscription (only if email is provided)
resource "aws_sns_topic_subscription" "email" {
  count = var.alarm_email != "" ? 1 : 0

  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

# ---- Alarm 1: CPU Utilization ----
# Triggers when average CPU usage exceeds threshold for 5 minutes
# WHY THIS MATTERS:
# High CPU on the inference server means:
# - Prediction latency increases
# - Requests may time out
# - Need to scale up (larger instance) or scale out (more instances)
resource "aws_cloudwatch_metric_alarm" "cpu_high" {
  alarm_name          = "${var.project_name}-cpu-high-${var.environment}"
  alarm_description   = "CPU utilization exceeded ${var.cpu_alarm_threshold}% for 5 minutes"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2          # Must breach 2 consecutive periods
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = 300        # 5-minute evaluation window
  statistic           = "Average"
  threshold           = var.cpu_alarm_threshold
  treat_missing_data  = "missing"  # Don't alarm on missing data (instance might be stopped)

  dimensions = {
    InstanceId = aws_instance.app.id
  }

  alarm_actions = [aws_sns_topic.alarms.arn]
  ok_actions    = [aws_sns_topic.alarms.arn]  # Notify when alarm clears too

  tags = {
    Name     = "${var.project_name}-cpu-alarm-${var.environment}"
    Severity = "warning"
  }
}

# ---- Alarm 2: Status Check Failed ----
# Triggers when EC2 status checks fail (instance unreachable)
# WHY: Detects hardware failures, network issues, or kernel panics
# that aren't caught by application-level monitoring
resource "aws_cloudwatch_metric_alarm" "status_check" {
  alarm_name          = "${var.project_name}-status-check-${var.environment}"
  alarm_description   = "EC2 instance status check failed"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "StatusCheckFailed"
  namespace           = "AWS/EC2"
  period              = 60
  statistic           = "Maximum"
  threshold           = 0

  dimensions = {
    InstanceId = aws_instance.app.id
  }

  alarm_actions = [aws_sns_topic.alarms.arn]

  tags = {
    Name     = "${var.project_name}-status-check-alarm-${var.environment}"
    Severity = "critical"
  }
}

# ---- Custom Metric Alarms ----
# These alarms monitor custom metrics pushed by the inference service.
# PREREQUISITE: The inference service must push these metrics to CloudWatch
# (in addition to Prometheus exposition). In production, you'd use
# CloudWatch Agent or a Prometheus-to-CloudWatch bridge.

# Alarm 3: High Error Rate
resource "aws_cloudwatch_metric_alarm" "error_rate" {
  alarm_name          = "${var.project_name}-error-rate-${var.environment}"
  alarm_description   = "Inference service error rate exceeded threshold"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 3
  metric_name         = "ErrorCount"
  namespace           = "${var.project_name}/inference"
  period              = 300
  statistic           = "Sum"
  threshold           = 50  # More than 50 errors in 5 minutes
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.alarms.arn]
  ok_actions    = [aws_sns_topic.alarms.arn]

  tags = {
    Name     = "${var.project_name}-error-rate-alarm-${var.environment}"
    Severity = "warning"
  }
}

# Alarm 4: Anomaly Spike
# Detects when the ML model is flagging an unusual number of anomalies
# This could indicate:
# - A real incident (DDoS, fraud, system failure)
# - Model drift (model needs retraining)
# - Data quality issue (upstream service sending bad data)
resource "aws_cloudwatch_metric_alarm" "anomaly_spike" {
  alarm_name          = "${var.project_name}-anomaly-spike-${var.environment}"
  alarm_description   = "Anomaly detection rate spiked — possible incident or model drift"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "AnomalyCount"
  namespace           = "${var.project_name}/inference"
  period              = 300
  statistic           = "Sum"
  threshold           = 100  # More than 100 anomalies in 5 minutes
  treat_missing_data  = "notBreaching"

  alarm_actions = [aws_sns_topic.alarms.arn]
  ok_actions    = [aws_sns_topic.alarms.arn]

  tags = {
    Name     = "${var.project_name}-anomaly-spike-alarm-${var.environment}"
    Severity = "critical"
  }
}
