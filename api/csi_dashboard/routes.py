"""
routes.py

HTTP routes for the CSI intrusion dashboard API.

    GET  /api/status        - system/baseline/alert summary
    GET  /api/alerts        - alert history
    POST /api/recalibrate   - explicitly set a new baseline
    POST /api/upload-csv    - upload+analyze a CSI CSV window

Every response is JSON. No authentication. This module contains no SQL
(see database.py) and no feature-extraction math (see ml_logic.py) — it
only validates requests and wires the two together.
"""

from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request

from . import database, ml_logic
from .validators import FileValidationError, validate_and_read_csv

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _db_path() -> str:
    return current_app.config["DATABASE_PATH"]


@api_bp.get("/status")
def get_status():
    """Return overall system status: baseline state and alert summary."""
    db_path = _db_path()
    baseline = database.get_baseline(db_path)
    latest_alert = database.get_latest_alert(db_path)

    body = {
        "server_time": datetime.now(timezone.utc).isoformat(),
        "baseline_set": baseline is not None,
        "baseline_set_at": baseline["set_at"] if baseline else None,
        "total_alerts": database.count_alerts(db_path),
        "latest_alert": latest_alert,
    }
    return jsonify(body), 200


@api_bp.get("/alerts")
def get_alerts():
    """Return recent alert history, most recent first.

    Query params:
        limit: max rows to return (default 50, clamped to [1, 500]).
        since: optional ISO-8601 timestamp; only alerts at/after this
            time are returned.
    """
    db_path = _db_path()

    raw_limit = request.args.get("limit", "50")
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"error": "'limit' must be an integer."}), 400
    limit = max(1, min(limit, 500))

    since = request.args.get("since")

    alerts = database.fetch_alerts(db_path, limit=limit, since=since)
    return jsonify({"count": len(alerts), "alerts": alerts}), 200


@api_bp.post("/recalibrate")
def post_recalibrate():
    """Explicitly set a new baseline feature vector.

    This is the ONLY way the baseline changes — nothing else in this API
    updates it automatically, including a "drifted" reading from
    /api/upload-csv. The caller is expected to have independently
    confirmed the room is empty before calling this.

    Body (JSON): {"features": {"mean_amplitude": 12.3, ...}}
    """
    payload = request.get_json(silent=True)
    if not payload or "features" not in payload:
        return jsonify({"error": "Request body must be JSON with a 'features' object."}), 400

    features = payload["features"]
    if not isinstance(features, dict) or not features:
        return jsonify({"error": "'features' must be a non-empty object of numeric values."}), 400

    try:
        numeric_features = {str(key): float(value) for key, value in features.items()}
    except (TypeError, ValueError):
        return jsonify({"error": "'features' values must all be numbers."}), 400

    result = database.set_baseline(db_path=_db_path(), features=numeric_features)
    return jsonify({"message": "Baseline recalibrated.", "baseline": result}), 200


@api_bp.post("/upload-csv")
def post_upload_csv():
    """Accept a CSI CSV upload, analyze it, and record an alert if anomalous.

    Form field:
        file: a .csv file, <= the configured upload size limit.
    """
    db_path = _db_path()
    max_bytes = current_app.config.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)

    file_storage = request.files.get("file")
    try:
        df = validate_and_read_csv(file_storage, max_bytes=max_bytes)
    except FileValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    try:
        features = ml_logic.extract_feature_vector(df)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    baseline_record = database.get_baseline(db_path)
    if baseline_record is None:
        return (
            jsonify(
                {
                    "message": "No baseline is set yet. Call POST /api/recalibrate first.",
                    "features": features,
                    "baseline_set": False,
                }
            ),
            200,
        )

    distance = ml_logic.compute_distance(features, baseline_record["features"])
    severity = ml_logic.classify_distance(distance)

    alert = None
    if severity in ("warning", "alert"):
        message = f"CSI deviation detected (severity={severity}, distance={distance:.4f})."
        alert = database.insert_alert(db_path, distance=distance, severity=severity, message=message)

    return (
        jsonify(
            {
                "features": features,
                "distance": distance,
                "severity": severity,
                "alert_created": alert is not None,
                "alert": alert,
            }
        ),
        200,
    )
