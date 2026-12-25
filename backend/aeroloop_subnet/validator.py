"""Offline-first validator scoring harness for correction challenges."""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple, Union

import agent

from .protocol import CorrectionChallenge, CorrectionResponse, PARAM_KEYS, canonical_json, commitment_hash


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def validate_params(params: Mapping[str, Any]) -> List[str]:
    errors: List[str] = []
    unknown = sorted(set(params) - set(PARAM_KEYS))
    missing = sorted(set(PARAM_KEYS) - set(params))
    if unknown:
        errors.append(f"unknown params: {', '.join(unknown)}")
    if missing:
        errors.append(f"missing params: {', '.join(missing)}")
    for key in PARAM_KEYS:
        if key not in params:
            continue
        if not _finite(params[key]):
            errors.append(f"{key} is not finite")
            continue
        lo, hi = agent.PARAM_BOUNDS[key]
        if not lo <= float(params[key]) <= hi:
            errors.append(f"{key} outside [{lo}, {hi}]")
    return errors


def score_response(
    challenge: CorrectionChallenge,
    response: CorrectionResponse,
    holdout: List[Dict[str, Any]],
) -> Dict[str, Any]:
    errors: List[str] = []
    if response.protocol_version != challenge.protocol_version:
        errors.append("protocol version mismatch")
    if response.challenge_id != challenge.challenge_id:
        errors.append("challenge id mismatch")
    errors.extend(validate_params(response.params))

    recomputed = commitment_hash(response)
    commitment_matches = response.commitment_sha256 == recomputed
    if not commitment_matches:
        errors.append("commitment hash does not match canonical response payload")

    metrics: Optional[Dict[str, Any]] = None
    if not errors:
        metrics = agent._score(response.params, holdout)
        if not metrics.get("n") or not math.isfinite(metrics.get("mae", float("nan"))):
            errors.append("no scorable holdout rows")
            metrics = None

    return {
        "status": "scored" if not errors else "invalid",
        "errors": errors,
        "response_sha256": recomputed,
        "commitment_matches": commitment_matches,
        "metrics": metrics,
    }


def _params_fingerprint(params: Mapping[str, Any]) -> str:
    return canonical_json({key: round(float(params[key]), 4) for key in PARAM_KEYS if key in params})


def evaluate_round(
    challenge: CorrectionChallenge,
    responses: Iterable[Tuple[str, Union[CorrectionResponse, Exception, None]]],
    holdout: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Score a round and derive simple v0.1 weights.

    Raw credit is improvement in holdout MAE over the committed incumbent.
    Exact duplicate parameter vectors are first-seen-wins: later copies receive
    zero credit. This is intentionally small and inspectable, not a final
    production incentive mechanism.
    """
    incumbent = agent._score(challenge.incumbent_params, holdout)
    incumbent_mae = float(incumbent.get("mae", float("nan")))
    miners: List[Dict[str, Any]] = []
    seen: Dict[str, str] = {}

    for miner_id, response in responses:
        if not isinstance(response, CorrectionResponse):
            detail = "no response" if response is None else str(response)
            miners.append({
                "miner_id": miner_id,
                "model": None,
                "status": "transport_error",
                "errors": [detail],
                "response_sha256": None,
                "commitment_matches": False,
                "duplicate_of": None,
                "params": None,
                "analysis": None,
                "mae": None,
                "metrics": None,
                "raw_credit": 0.0,
            })
            continue

        scored = score_response(challenge, response, holdout)
        mae = None
        raw_credit = 0.0
        duplicate_of = None
        if scored["status"] == "scored" and scored["metrics"]:
            mae = float(scored["metrics"]["mae"])
            raw_credit = max(0.0, incumbent_mae - mae) if math.isfinite(incumbent_mae) else 0.0
            fingerprint = _params_fingerprint(response.params)
            duplicate_of = seen.get(fingerprint)
            if duplicate_of is not None:
                raw_credit = 0.0
                scored["errors"].append(f"duplicate parameters of {duplicate_of}")
            else:
                seen[fingerprint] = miner_id
        miners.append({
            "miner_id": miner_id,
            "model": response.model,
            "status": scored["status"],
            "errors": scored["errors"],
            "response_sha256": scored["response_sha256"],
            "commitment_matches": scored["commitment_matches"],
            "duplicate_of": duplicate_of,
            "params": dict(response.params),
            "analysis": dict(response.analysis),
            "mae": mae,
            "metrics": scored["metrics"],
            "raw_credit": raw_credit,
        })

    total_credit = sum(m["raw_credit"] for m in miners)
    weights: Dict[str, float] = {}
    for m in miners:
        weight = m["raw_credit"] / total_credit if total_credit else 0.0
        m["weight"] = round(weight, 8)
        weights[m["miner_id"]] = m["weight"]

    timestamps = [row["timestamp"] for row in holdout]
    return {
        "kind": "aeroloop-subnet-round-evidence",
        "protocol_version": challenge.protocol_version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "synthetic": challenge.synthetic,
        "data_source": challenge.data_source,
        "challenge_sha256": hashlib.sha256(
            canonical_json(challenge.model_dump(mode="json")).encode("utf-8")
        ).hexdigest(),
        "challenge": {
            "challenge_id": challenge.challenge_id,
            "species": challenge.species,
            "tune_cutoff": challenge.tune_cutoff,
            "tune_n": len(challenge.tune),
            "holdout_n": len(holdout),
            "holdout_window": {"from": min(timestamps), "to": max(timestamps)} if timestamps else None,
            "incumbent_version": challenge.incumbent_version,
            "incumbent_params": challenge.incumbent_params,
        },
        "incumbent": incumbent,
        "miners": miners,
        "weights": weights,
        "holdout_sha256": hashlib.sha256(
            canonical_json(holdout).encode("utf-8")
        ).hexdigest(),
        "holdout_reveal": holdout,
        "integrity_notes": [
            "fixture values are synthetic replay data, not measurements",
            "post-cutoff holdout truth is validator-owned and absent from miner challenges",
            "holdout rows are revealed after scoring so the evidence bundle is self-contained",
            "hashes make the bundle tamper-evident but do not prove timing until anchored or published",
            "later exact duplicate parameter vectors receive zero credit",
        ],
    }
