"""
CSI signal analysis and anomaly detection logic.

Feature extraction is independent of Flask and SQLite so that the
functions can be tested independently.
"""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
import pandas as pd


__all__ = [
    "identify_subcarrier_columns",
    "extract_feature_vector",
    "compute_distance",
    "classify_distance",
    "DISTANCE_THRESHOLD_WARNING",
    "DISTANCE_THRESHOLD_ALERT",
]


# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------

_NON_SUBCARRIER_COLUMNS = {
    "timestamp",
    "device_id",
}

# These are intentionally simple for the first version.
# We will make them adaptive later.
DISTANCE_THRESHOLD_WARNING = 1.5
DISTANCE_THRESHOLD_ALERT = 3.0


# ---------------------------------------------------------
# Feature identification
# ---------------------------------------------------------

def identify_subcarrier_columns(df: pd.DataFrame) -> List[str]:
    """
    Identify numeric CSI subcarrier columns.

    Every numeric column except timestamp/device_id is treated
    as a CSI subcarrier.
    """

    cols = [
        col
        for col in df.columns
        if (
            col not in _NON_SUBCARRIER_COLUMNS
            and pd.api.types.is_numeric_dtype(df[col])
        )
    ]

    if not cols:
        raise ValueError(
            "No numeric subcarrier columns found in the uploaded CSV "
            "(expected columns besides 'timestamp' and 'device_id')."
        )

    return cols


# ---------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------

def extract_feature_vector(df: pd.DataFrame) -> Dict[str, float]:
    """
    Extract a compact statistical feature vector from CSI data.

    Features:
        mean_amplitude
        standard_deviation
        rms
        signal_energy
        amplitude_range
        variance
        median
        maximum
        minimum
    """

    subcarrier_cols = identify_subcarrier_columns(df)

    values = (
        df[subcarrier_cols]
        .to_numpy(dtype=float)
        .reshape(-1)
    )

    if len(values) == 0:
        raise ValueError("CSI dataset contains no values.")

    if np.isnan(values).any():
        raise ValueError(
            "Uploaded CSV contains missing (NaN) values "
            "in subcarrier columns."
        )

    mean_amplitude = float(np.mean(values))
    standard_deviation = float(np.std(values))

    # RMS is much more stable than using raw sum-of-squares
    # when comparing datasets.
    rms = float(np.sqrt(np.mean(np.square(values))))

    # Energy is normalized by number of samples.
    normalized_energy = float(np.mean(np.square(values)))

    amplitude_range = float(
        np.max(values) - np.min(values)
    )

    variance = float(np.var(values))
    median = float(np.median(values))
    maximum = float(np.max(values))
    minimum = float(np.min(values))

    return {
        "mean_amplitude": mean_amplitude,
        "standard_deviation": standard_deviation,
        "rms": rms,
        "signal_energy": normalized_energy,
        "amplitude_range": amplitude_range,
        "variance": variance,
        "median": median,
        "maximum": maximum,
        "minimum": minimum,
    }


# ---------------------------------------------------------
# Distance calculation
# ---------------------------------------------------------

def compute_distance(
    current: Dict[str, float],
    baseline: Dict[str, float],
) -> float:
    """
    Compute a normalized relative Euclidean distance.

    Each feature is normalized against the baseline magnitude
    so that features such as signal energy cannot dominate the
    entire distance calculation.
    """

    shared_keys = set(current.keys()) & set(baseline.keys())

    if not shared_keys:
        raise ValueError(
            "Current and baseline feature vectors share no common keys."
        )

    normalized_differences = []

    for key in sorted(shared_keys):

        current_value = float(current[key])
        baseline_value = float(baseline[key])

        # Prevent division by zero.
        scale = max(abs(baseline_value), 1e-6)

        relative_difference = (
            current_value - baseline_value
        ) / scale

        normalized_differences.append(
            relative_difference
        )

    return float(
        math.sqrt(
            sum(
                difference ** 2
                for difference in normalized_differences
            )
        )
    )
    

# ---------------------------------------------------------
# Severity classification
# ---------------------------------------------------------

def classify_distance(distance: float) -> str:
    """
    Classify normalized anomaly distance.

    Returns:
        normal
        warning
        alert
    """

    if distance >= DISTANCE_THRESHOLD_ALERT:
        return "alert"

    if distance >= DISTANCE_THRESHOLD_WARNING:
        return "warning"

    return "normal"