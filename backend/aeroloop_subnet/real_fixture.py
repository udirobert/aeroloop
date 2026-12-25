"""Frozen real sensor/reference fixture for subnet replay.

The rows are real hourly measurement series exported from the existing NL audit
corpus. They are committed so tests and judges can replay the round without the
local AeroLoop database or repeated upstream API calls.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .fixtures import split_fixture
from .protocol import CorrectionChallenge, CorrectionExample, PROTOCOL_VERSION

REAL_PAIR_PATH = (
    Path(__file__).parent
    / "fixture_data"
    / "nl-sc89661-nl49680-pm25-2026-10-31_2026-11-08.json"
)

IDENTITY_INCUMBENT_PARAMS = {
    "scale": 1.0,
    "humidity_coef": 0.0,
    "wind_coef": 0.0,
    "precip_coef": 0.0,
    "bias": 0.0,
}


def load_real_pair_document(path: Path = REAL_PAIR_PATH) -> Dict[str, Any]:
    doc = json.loads(path.read_text())
    if doc.get("kind") != "aeroloop-subnet-real-pair-fixture":
        raise ValueError(f"unexpected real fixture kind in {path}")
    if doc.get("synthetic") is not False:
        raise ValueError("real fixture must be explicitly non-synthetic")
    return doc


def real_pairs(path: Path = REAL_PAIR_PATH) -> List[Dict[str, Any]]:
    return list(load_real_pair_document(path)["rows"])


def build_real_challenge(path: Path = REAL_PAIR_PATH) -> Tuple[CorrectionChallenge, List[Dict[str, Any]]]:
    doc = load_real_pair_document(path)
    rows = list(doc["rows"])
    tune, holdout = split_fixture(rows)
    challenge = CorrectionChallenge(
        protocol_version=PROTOCOL_VERSION,
        challenge_id="nl-sc89661-nl49680-pm25-2026-10-31_2026-11-08",
        created_at=doc["generated_at"],
        species="PM25",
        synthetic=False,
        data_source=(
            "sensor.community sc:89661 hourly means vs RIVM Luchtmeetnet "
            "NL49680 reference measurements"
        ),
        tune_cutoff=tune[-1]["timestamp"],
        incumbent_version="identity-raw-sensor-v0",
        incumbent_params=dict(IDENTITY_INCUMBENT_PARAMS),
        tune=[CorrectionExample.model_validate(row) for row in tune],
    )
    return challenge, holdout
