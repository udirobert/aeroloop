"""Prediction strategies: baseline (v1) and improved (v2).

Each strategy is a versioned, inspectable function. The agent can rewrite
strategy params by editing the strategy JSON on disk (see agent.py).
"""
from __future__ import annotations

from typing import Any, Dict


def baseline_v1(features: Dict[str, Any]) -> float:
    """v1: trust the CAMS model PM2.5, lightly corrected for humidity."""
    pm = features.get("pm25_model")
    if pm is None:
        return 0.0
    humidity = features.get("humidity") or 50.0
    # simple correction: high humidity inflates model PM2.5
    correction = 1.0 - (humidity - 50.0) * 0.002
    return round(float(pm) * correction, 2)


def subject_measurement(features: Dict[str, Any]) -> Any:
    """Measured subject series being corrected, or its backwards-compatible model input."""
    for key in ("pm25_subject", "pm10_subject", "pm25_model", "pm10_model"):
        if features.get(key) is not None:
            return features.get(key)
    return None


def subject_pm25(features: Dict[str, Any]) -> Any:
    """Backwards-compatible name for the single-species subject measurement helper."""
    return subject_measurement(features)


def improved_v2(features: Dict[str, Any], params: Dict[str, Any]) -> float:
    """v2: scale*subject measurement + weather + bias correction.

    pred = scale*subject + humidity_coef*(humidity-50)
         + wind_coef*(wind-5) + precip_coef*precipitation + bias

    `pm25_model` remains the backwards-compatible key for modelled input.
    Measured subject rows use `pm25_subject` or `pm10_subject`; a challenge
    contains only one species, so the helper does not mix measurements.
    """
    pm = subject_pm25(features)
    if pm is None:
        return 0.0
    humidity = features.get("humidity") or 50.0
    wind = features.get("wind_speed") or 5.0
    precip = features.get("precipitation") or 0.0

    humidity_coef = params.get("humidity_coef", -0.05)
    wind_coef = params.get("wind_coef", -0.3)
    precip_coef = params.get("precip_coef", -0.5)
    scale = params.get("scale", 1.0)  # multiplicative term; absent = 1.0
    bias = params.get("bias", 2.0)

    val = scale * float(pm)
    val += humidity_coef * (humidity - 50.0)
    val += wind_coef * (wind - 5.0)
    val += precip_coef * precip
    val += bias
    return round(max(0.0, val), 2)


STRATEGY_REGISTRY = {
    "v1-baseline": {"fn": baseline_v1, "params": {}},
    "v2-improved": {
        "fn": improved_v2,
        "params": {"humidity_coef": -0.05, "wind_coef": -0.3, "precip_coef": -0.5, "bias": 2.0},
    },
}


def predict(
    strategy_version: str, features: Dict[str, Any], params: Dict[str, Any] | None = None
) -> float:
    entry = STRATEGY_REGISTRY[strategy_version]
    fn = entry["fn"]
    p = params if params is not None else entry["params"]
    if strategy_version.startswith("v1"):
        return fn(features)
    return fn(features, p)
