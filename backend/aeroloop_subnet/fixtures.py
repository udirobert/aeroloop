"""Deterministic replay fixture for the first local subnet round.

The values are synthetic model-input/truth pairs. They are a reproducibility
fixture only and must never be presented as measurements.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from .protocol import CorrectionChallenge, CorrectionExample, PROTOCOL_VERSION

HOLDOUT_FRACTION = 1 / 3


def deterministic_pairs(n: int = 24, start: datetime | None = None) -> List[Dict[str, Any]]:
    start = start or datetime(2026, 1, 1, tzinfo=timezone.utc)
    pairs: List[Dict[str, Any]] = []
    for i in range(n):
        ts = start + timedelta(hours=i)
        pm = 10.0 + (i % 7)
        pairs.append({
            "station_id": "fixture-a" if i % 2 == 0 else "fixture-b",
            "timestamp": ts.isoformat(),
            "inputs": {
                "pm25_model": pm,
                "no2_model": 20.0,
                "humidity": 60.0,
                "wind_speed": 8.0,
                "temperature": 12.0,
                "precipitation": 0.0,
                "timestamp": ts.isoformat(),
            },
            "actual": pm + 1.5,
        })
    return pairs


def split_fixture(pairs: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    ordered = sorted(pairs, key=lambda row: row["timestamp"])
    cut = max(1, int(len(ordered) * (1 - HOLDOUT_FRACTION)))
    if len(ordered) - cut < 2:
        cut = max(0, len(ordered) - 2)
    return ordered[:cut], ordered[cut:]


def build_challenge(pairs: List[Dict[str, Any]] | None = None) -> Tuple[CorrectionChallenge, List[Dict[str, Any]]]:
    rows = pairs if pairs is not None else deterministic_pairs()
    tune, holdout = split_fixture(rows)
    challenge = CorrectionChallenge(
        protocol_version=PROTOCOL_VERSION,
        challenge_id="fixture-pm25-2026-01-01",
        created_at="2026-01-01T00:00:00+00:00",
        species="PM25",
        synthetic=True,
        data_source="deterministic_fixture",
        tune_cutoff=tune[-1]["timestamp"],
        incumbent_version="v2-improved",
        incumbent_params={
            "scale": 1.0,
            "humidity_coef": -0.05,
            "wind_coef": -0.3,
            "precip_coef": -0.5,
            "bias": 2.0,
        },
        tune=[CorrectionExample.model_validate(row) for row in tune],
    )
    return challenge, holdout


def fixture_document() -> Dict[str, Any]:
    challenge, holdout = build_challenge()
    return {
        "kind": "aeroloop-subnet-fixture",
        "synthetic": True,
        "challenge": challenge.model_dump(mode="json"),
        "hidden_holdout": holdout,
    }


if __name__ == "__main__":
    print(json.dumps(fixture_document(), indent=2, sort_keys=True))
