"""Versioned challenge/response schemas for the correction subnet."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

PROTOCOL_VERSION = "aeroloop-correction/0.1"
PARAM_KEYS = ("scale", "humidity_coef", "wind_coef", "precip_coef", "bias")


class CorrectionExample(BaseModel):
    """One matched model-input/reference-truth row.

    `actual` is present in validator-owned tune and holdout data. A challenge
    sent to a miner contains only tune rows; post-cutoff truth is never sent.
    """

    model_config = ConfigDict(extra="forbid")

    station_id: str
    timestamp: str
    inputs: Dict[str, Any]
    actual: Optional[float] = None


class CorrectionChallenge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_version: str = PROTOCOL_VERSION
    challenge_id: str
    created_at: str
    species: Literal["PM25", "PM10"] = "PM25"
    synthetic: bool = True
    data_source: str = "deterministic_fixture"
    tune_cutoff: str
    incumbent_version: str
    incumbent_params: Dict[str, float]
    tune: List[CorrectionExample] = Field(min_length=6)


class CorrectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    protocol_version: str = PROTOCOL_VERSION
    challenge_id: str
    kind: Literal["parametric_correction_v1"] = "parametric_correction_v1"
    params: Dict[str, float]
    analysis: Dict[str, str] = Field(default_factory=dict)
    model: str = "deterministic-heuristic"
    commitment_sha256: str = ""


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def response_payload(response: CorrectionResponse) -> str:
    return canonical_json(response.model_dump(mode="json", exclude={"commitment_sha256"}))


def commitment_hash(response: CorrectionResponse) -> str:
    return hashlib.sha256(response_payload(response).encode("utf-8")).hexdigest()


def with_commitment(response: CorrectionResponse) -> CorrectionResponse:
    return response.model_copy(update={"commitment_sha256": commitment_hash(response)})
