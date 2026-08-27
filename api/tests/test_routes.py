"""
test_routes.py

Pytest tests for the CSI intrusion dashboard Flask API. Uses Flask's test
client and a fresh temporary SQLite file per test (via the `app` fixture),
so tests never touch a shared/real database.
"""

from __future__ import annotations

import io
import json

import pytest

from csi_dashboard import create_app
from csi_dashboard.config import TestConfig
from csi_dashboard.ml_logic import extract_feature_vector

import pandas as pd


def _make_config(db_path: str, max_content_length: int = 10 * 1024 * 1024):
    class _Cfg(TestConfig):
        DATABASE_PATH = db_path
        MAX_CONTENT_LENGTH = max_content_length
        MAX_UPLOAD_BYTES = max_content_length

    return _Cfg


@pytest.fixture
def app(tmp_path):
    db_path = str(tmp_path / "test.sqlite3")
    application = create_app(config_object=_make_config(db_path))
    application.config.update(TESTING=True)
    yield application


@pytest.fixture
def client(app):
    return app.test_client()


def csv_bytes(values: list[list[float]], n_subcarriers: int = 3) -> bytes:
    """Build a small CSI CSV: timestamp, device_id, csi_1..csi_n."""
    header = "timestamp,device_id," + ",".join(f"csi_{i+1}" for i in range(n_subcarriers))
    lines = [header]
    for t, row in enumerate(values):
        lines.append(f"{t},dev_A," + ",".join(str(v) for v in row))
    return ("\n".join(lines) + "\n").encode("utf-8")


BASELINE_ROWS = [[1.0, 1.1, 0.9] for _ in range(10)]
NEAR_BASELINE_ROWS = [[1.01, 1.09, 0.91] for _ in range(10)]
DRIFTED_ROWS = [[500.0, 480.0, 510.0] for _ in range(10)]


def upload(client, content: bytes, filename: str = "sample.csv"):
    return client.post(
        "/api/upload-csv",
        data={"file": (io.BytesIO(content), filename)},
        content_type="multipart/form-data",
    )


# --------------------------------------------------------------------------
# GET /api/status
# --------------------------------------------------------------------------


def test_status_initial_state(client) -> None:
    resp = client.get("/api/status")
    assert resp.status_code == 200
    assert resp.content_type.startswith("application/json")

    body = resp.get_json()
    assert body["baseline_set"] is False
    assert body["baseline_set_at"] is None
    assert body["total_alerts"] == 0
    assert body["latest_alert"] is None
    assert "server_time" in body


def test_status_reflects_baseline_after_recalibrate(client) -> None:
    client.post("/api/recalibrate", json={"features": {"mean_amplitude": 1.0}})
    resp = client.get("/api/status")
    body = resp.get_json()
    assert body["baseline_set"] is True
    assert body["baseline_set_at"] is not None


# --------------------------------------------------------------------------
# GET /api/alerts
# --------------------------------------------------------------------------


def test_alerts_empty_initially(client) -> None:
    resp = client.get("/api/alerts")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body == {"count": 0, "alerts": []}


def test_alerts_returns_created_alert(client) -> None:
    baseline_features = extract_feature_vector(pd.read_csv(io.BytesIO(csv_bytes(BASELINE_ROWS))))
    client.post("/api/recalibrate", json={"features": baseline_features})

    upload(client, csv_bytes(DRIFTED_ROWS))

    resp = client.get("/api/alerts")
    body = resp.get_json()
    assert body["count"] == 1
    assert body["alerts"][0]["severity"] in ("warning", "alert")


def test_alerts_limit_param_is_clamped(client) -> None:
    resp = client.get("/api/alerts?limit=99999")
    assert resp.status_code == 200  # clamped internally, not an error

    resp = client.get("/api/alerts?limit=not-a-number")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


# --------------------------------------------------------------------------
# POST /api/recalibrate
# --------------------------------------------------------------------------


def test_recalibrate_sets_baseline(client) -> None:
    resp = client.post("/api/recalibrate", json={"features": {"mean_amplitude": 5.0, "standard_deviation": 0.5}})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["baseline"]["features"] == {"mean_amplitude": 5.0, "standard_deviation": 0.5}
    assert "set_at" in body["baseline"]


def test_recalibrate_rejects_missing_body(client) -> None:
    resp = client.post("/api/recalibrate")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_recalibrate_rejects_missing_features_key(client) -> None:
    resp = client.post("/api/recalibrate", json={"not_features": 1})
    assert resp.status_code == 400


def test_recalibrate_rejects_empty_features(client) -> None:
    resp = client.post("/api/recalibrate", json={"features": {}})
    assert resp.status_code == 400


def test_recalibrate_rejects_non_numeric_feature_values(client) -> None:
    resp = client.post("/api/recalibrate", json={"features": {"mean_amplitude": "not-a-number"}})
    assert resp.status_code == 400


def test_recalibrate_overwrites_previous_baseline(client) -> None:
    client.post("/api/recalibrate", json={"features": {"mean_amplitude": 1.0}})
    resp = client.post("/api/recalibrate", json={"features": {"mean_amplitude": 2.0}})
    body = resp.get_json()
    assert body["baseline"]["features"] == {"mean_amplitude": 2.0}

    status = client.get("/api/status").get_json()
    assert status["baseline_set"] is True


# --------------------------------------------------------------------------
# POST /api/upload-csv — validation
# --------------------------------------------------------------------------


def test_upload_no_file_returns_400(client) -> None:
    resp = client.post("/api/upload-csv", data={}, content_type="multipart/form-data")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_upload_wrong_extension_returns_400(client) -> None:
    resp = upload(client, b"not,really,csv\n1,2,3\n", filename="sample.txt")
    assert resp.status_code == 400
    assert "csv" in resp.get_json()["error"].lower()


def test_upload_empty_file_returns_400(client) -> None:
    resp = upload(client, b"", filename="empty.csv")
    assert resp.status_code == 400


def test_upload_malformed_csv_returns_400(client) -> None:
    # Ragged rows: header has 2 fields, second data row has 3 -> parser error.
    malformed = b"a,b\n1,2\n3,4,5\n"
    resp = upload(client, malformed, filename="bad.csv")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_upload_csv_with_no_numeric_subcarrier_columns_returns_400(client) -> None:
    content = b"timestamp,device_id\n0,dev_A\n1,dev_A\n"
    resp = upload(client, content, filename="meta_only.csv")
    assert resp.status_code == 400


def test_upload_over_size_limit_returns_413(tmp_path) -> None:
    # Use a small MAX_CONTENT_LENGTH so we don't need to build a real 10MB file.
    db_path = str(tmp_path / "small_limit.sqlite3")
    small_app = create_app(config_object=_make_config(db_path, max_content_length=100))
    small_client = small_app.test_client()

    big_content = csv_bytes([[1.0, 2.0, 3.0]] * 50)  # comfortably over 100 bytes
    assert len(big_content) > 100

    resp = small_client.post(
        "/api/upload-csv",
        data={"file": (io.BytesIO(big_content), "big.csv")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 413
    assert "error" in resp.get_json()


# --------------------------------------------------------------------------
# POST /api/upload-csv — analysis behavior
# --------------------------------------------------------------------------


def test_upload_without_baseline_reports_no_baseline(client) -> None:
    resp = upload(client, csv_bytes(BASELINE_ROWS))
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["baseline_set"] is False
    assert "features" in body

    # No alert should have been created, and the baseline is still unset.
    assert client.get("/api/alerts").get_json()["count"] == 0
    assert client.get("/api/status").get_json()["baseline_set"] is False


def test_upload_near_baseline_data_is_normal_and_creates_no_alert(client) -> None:
    baseline_features = extract_feature_vector(pd.read_csv(io.BytesIO(csv_bytes(BASELINE_ROWS))))
    client.post("/api/recalibrate", json={"features": baseline_features})

    resp = upload(client, csv_bytes(NEAR_BASELINE_ROWS))
    body = resp.get_json()

    assert resp.status_code == 200
    assert body["severity"] == "normal"
    assert body["alert_created"] is False
    assert body["alert"] is None
    assert client.get("/api/alerts").get_json()["count"] == 0


def test_upload_drifted_data_creates_alert(client) -> None:
    baseline_features = extract_feature_vector(pd.read_csv(io.BytesIO(csv_bytes(BASELINE_ROWS))))
    client.post("/api/recalibrate", json={"features": baseline_features})

    resp = upload(client, csv_bytes(DRIFTED_ROWS))
    body = resp.get_json()

    assert resp.status_code == 200
    assert body["severity"] in ("warning", "alert")
    assert body["alert_created"] is True
    assert body["alert"]["id"] is not None

    status = client.get("/api/status").get_json()
    assert status["total_alerts"] == 1
    assert status["latest_alert"]["severity"] == body["severity"]


def test_upload_does_not_change_baseline_even_when_it_creates_an_alert(client) -> None:
    baseline_features = extract_feature_vector(pd.read_csv(io.BytesIO(csv_bytes(BASELINE_ROWS))))
    client.post("/api/recalibrate", json={"features": baseline_features})
    baseline_before = client.get("/api/status").get_json()["baseline_set_at"]

    upload(client, csv_bytes(DRIFTED_ROWS))  # triggers an alert

    baseline_after = client.get("/api/status").get_json()["baseline_set_at"]
    assert baseline_before == baseline_after  # unchanged — upload never recalibrates


# --------------------------------------------------------------------------
# Error handlers return JSON, not HTML
# --------------------------------------------------------------------------


def test_404_returns_json(client) -> None:
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404
    assert resp.content_type.startswith("application/json")
    assert "error" in resp.get_json()


def test_405_returns_json(client) -> None:
    resp = client.delete("/api/status")
    assert resp.status_code == 405
    assert resp.content_type.startswith("application/json")
    assert "error" in resp.get_json()
