"""Offline-first validator scoring harness for correction challenges."""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from statistics import median
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

import agent
import prediction

from .protocol import CorrectionChallenge, CorrectionResponse, PARAM_KEYS, canonical_json, commitment_hash


NEAR_DUPLICATE_DISTANCE = 0.005
OUTPUT_DUPLICATE_RMS_UGM3 = 0.25
LATENCY_TARGET_MS = 1000.0
LATENCY_WEIGHT = 0.1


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


def _unpack_response_item(item: Tuple[Any, ...], position: int) -> Tuple[str, Any, Optional[int], int]:
    """Accept legacy pairs and live fan-out tuples with latency/completion metadata."""
    if len(item) == 2:
        miner_id, response = item
        return str(miner_id), response, None, position
    if len(item) == 3:
        miner_id, response, latency_ms = item
        return str(miner_id), response, latency_ms, position
    miner_id, response, latency_ms, completion_index = item[:4]
    return str(miner_id), response, latency_ms, int(completion_index)


def _latency_score(latency_ms: Optional[int]) -> Optional[float]:
    """Responsiveness score in [0, 1]; unmeasured offline rows remain unscored."""
    if latency_ms is None:
        return None
    if not _finite(latency_ms) or latency_ms < 0:
        return 0.0
    return min(1.0, LATENCY_TARGET_MS / max(1.0, float(latency_ms)))


def _latency_factor(latency_ms: Optional[int]) -> float:
    """Small reward for responsiveness without overwhelming correction quality.

    Latency is a validator-side measurement and a weak compute-cost proxy. It
    can move at most LATENCY_WEIGHT of a valid response's credit. Rows without
    a measurement (legacy offline evidence) receive a neutral factor.
    """
    score = _latency_score(latency_ms)
    if score is None:
        return 1.0
    return (1.0 - LATENCY_WEIGHT) + LATENCY_WEIGHT * score


def _normalized_param_distance(a: Mapping[str, Any], b: Mapping[str, Any]) -> float:
    """RMS parameter distance after normalizing each dimension by its bounds width."""
    terms = []
    for key in PARAM_KEYS:
        lo, hi = agent.PARAM_BOUNDS[key]
        width = float(hi - lo)
        terms.append(((float(a[key]) - float(b[key])) / width) ** 2)
    return math.sqrt(sum(terms) / len(terms))


def _holdout_prediction_vector(params: Mapping[str, Any], holdout: List[Dict[str, Any]]) -> List[float]:
    return [float(prediction.predict("v2-improved", row["inputs"], dict(params))) for row in holdout]


def _rms_vector_distance(a: List[float], b: List[float]) -> float:
    if not a or len(a) != len(b):
        return float("inf")
    return math.sqrt(sum((left - right) ** 2 for left, right in zip(a, b)) / len(a))


def _window_scores(params: Mapping[str, Any], windows: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    scores = []
    for index, window in enumerate(windows):
        metrics = agent._score(dict(params), window)
        scores.append({
            "window_index": index,
            "n": metrics.get("n", 0),
            "from": window[0]["timestamp"] if window else None,
            "to": window[-1]["timestamp"] if window else None,
            "mae": metrics.get("mae"),
        })
    return scores


def _window_improvements(
    params: Mapping[str, Any],
    windows: List[List[Dict[str, Any]]],
    incumbent_windows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    out = []
    for miner_window, incumbent_window in zip(_window_scores(params, windows), incumbent_windows):
        miner_mae = miner_window.get("mae")
        incumbent_mae = incumbent_window.get("mae")
        improvement = None
        if _finite(miner_mae) and _finite(incumbent_mae):
            improvement = float(incumbent_mae) - float(miner_mae)
        out.append({
            **miner_window,
            "incumbent_mae": incumbent_mae,
            "improvement": improvement,
        })
    return out


def _robust_window_credit(window_improvements: List[Dict[str, Any]]) -> float:
    values = [row["improvement"] for row in window_improvements if row.get("improvement") is not None]
    if not values:
        return 0.0
    return max(0.0, float(median(values)))


def _duplicate_groups(rows: List[Dict[str, Any]]) -> List[List[int]]:
    """Group exact and near-duplicate parameter vectors with a tiny union-find."""
    eligible = [
        index for index, row in enumerate(rows)
        if row["status"] == "scored" and row["params"] is not None
    ]
    parent = {index: index for index in eligible}

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for pos, left in enumerate(eligible):
        for right in eligible[pos + 1:]:
            left_row = rows[left]
            right_row = rows[right]
            exact = left_row["params_fingerprint"] == right_row["params_fingerprint"]
            distance = _normalized_param_distance(left_row["params"], right_row["params"])
            if exact or distance <= NEAR_DUPLICATE_DISTANCE:
                union(left, right)

    groups: Dict[int, List[int]] = {}
    for index in eligible:
        groups.setdefault(find(index), []).append(index)
    return list(groups.values())


def _duplicate_groups_nontransitive(
    rows: List[Dict[str, Any]],
    prediction_vectors: Mapping[int, List[float]],
) -> List[List[int]]:
    """Group creditworthy duplicates without union-find chaining.

    Rows are considered in deterministic input order. Each row is compared only
    with the first member of each existing group, so a bridge response cannot
    merge two endpoints that are not themselves near duplicates. Duplicates are
    behavioural as well as parametric: parameter vectors may escape the small
    parameter threshold and still be grouped when their corrected holdout
    predictions are practically identical. Only positive-quality rows
    participate: a zero-quality incumbent repeat already earns nothing and must
    not be able to suppress a nearby useful correction.
    """
    eligible = [
        index for index, row in enumerate(rows)
        if row["status"] == "scored" and row["params"] is not None and row["quality_credit"] > 0
    ]
    groups: List[List[int]] = []
    for index in eligible:
        row = rows[index]
        for group in groups:
            leader = rows[group[0]]
            exact = row["params_fingerprint"] == leader["params_fingerprint"]
            distance = _normalized_param_distance(row["params"], leader["params"])
            output_distance = _rms_vector_distance(prediction_vectors[index], prediction_vectors[group[0]])
            if exact or distance <= NEAR_DUPLICATE_DISTANCE or output_distance <= OUTPUT_DUPLICATE_RMS_UGM3:
                group.append(index)
                break
        else:
            groups.append([index])
    return groups


def _duplicate_winner_key(row: Mapping[str, Any]) -> Tuple[Any, ...]:
    latency = row.get("latency_ms")
    return (
        latency is None,
        float(latency) if latency is not None else 0.0,
        int(row.get("completion_index", 10**9)),
        str(row["miner_id"]),
    )


INCENTIVE_V03 = "aeroloop-incentive/0.3"
INCENTIVE_V04 = "aeroloop-incentive/0.4"
INCENTIVE_V05 = "aeroloop-incentive/0.5"
INCENTIVE_VERSIONS = {INCENTIVE_V03, INCENTIVE_V04, INCENTIVE_V05}

ECONOMICS_KIND = "aeroloop-subnet-economics-v1"


def _usd_or_none(name: str, value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, bool) or not _finite(value) or value < 0:
        raise ValueError(f"{name} must be a finite non-negative USD amount or None")
    return float(value)


def economics_block(
    *,
    buyer_revenue_usd: float = 0.0,
    token_emissions_value_usd: Optional[float] = None,
    registration_fees_usd: Optional[float] = None,
) -> Dict[str, Any]:
    """Buyer-revenue vs emissions coverage for one evidence bundle.

    Sequencing rule (docs/research/helium-depin-lessons-2027-01.md): sell the
    proof first, tokenise the referee second. Buyer revenue is therefore an
    explicit operator-recorded input — never inferred from weights, token
    emissions, or registration fees. Testnet/local rounds record 0.0 buyer
    revenue and no mainnet emission valuation (null), so the ratio is null
    rather than a flattering invented number.
    """
    buyer = _usd_or_none("buyer_revenue_usd", buyer_revenue_usd)
    assert buyer is not None  # 0.0 default; _usd_or_none only returns None for None input
    emissions = _usd_or_none("token_emissions_value_usd", token_emissions_value_usd)
    fees = _usd_or_none("registration_fees_usd", registration_fees_usd)
    ratio: Optional[float] = None
    if emissions:  # positive valuation only; 0/None cannot form a ratio
        ratio = buyer / emissions
    if ratio is not None:
        coverage = ("buyer_revenue_covers_emissions" if ratio >= 1.0
                    else "emissions_exceed_buyer_revenue")
    elif buyer > 0:
        coverage = "buyer_revenue_recorded_emissions_unvalued"
    else:
        coverage = "no_buyer_revenue_recorded"
    return {
        "kind": ECONOMICS_KIND,
        "buyer_revenue_usd": buyer,
        "buyer_revenue_basis": (
            "explicit operator-recorded buyer payments for verification or "
            "correction outputs in this round; token emissions, weights, and "
            "registration fees are never counted as buyer revenue"
        ),
        "registration_fees_usd": fees,
        "registration_fees_basis": (
            "recorded separately when measured; never counted as buyer revenue"
        ),
        "token_emissions_value_usd": emissions,
        "token_emissions_basis": (
            "explicit USD valuation supplied by the operator; null when no "
            "mainnet emission valuation exists for this round (e.g. testnet)"
        ),
        "revenue_to_emissions_ratio": ratio,
        "coverage": coverage,
        "interpretation": (
            "below 1.0 the honest label is emissions without matching buyer "
            "revenue (emissions farming), not traction; null means the ratio "
            "is not measurable from this bundle"
        ),
    }


def evaluate_round(
    challenge: CorrectionChallenge,
    responses: Iterable[Tuple[Any, ...]],
    holdout: List[Dict[str, Any]],
    *,
    incentive_version: str = INCENTIVE_V03,
    buyer_revenue_usd: float = 0.0,
    token_emissions_value_usd: Optional[float] = None,
    registration_fees_usd: Optional[float] = None,
) -> Dict[str, Any]:
    """Score a round and derive inspectable v0.3 incentive weights.

    Quality credit is the median per-window improvement in holdout MAE over the
    committed incumbent, clipped at zero. This makes an isolated lucky window
    insufficient on its own. Exact duplicates and very close parameter vectors
    are grouped, with one winner selected by measured completion latency, then
    completion order, then miner id. Non-winners in a duplicate group receive
    zero credit. A small latency multiplier makes responsiveness visible
    without overwhelming correction quality.

    v0.4 adds the overall-accuracy guard adopted after the synthetic stress
    tests: quality credit is capped at the whole-period improvement, so a
    correction that improves most windows but worsens overall error earns
    nothing. v0.3 remains the default so frozen-wave replays are unchanged.
    """
    if incentive_version not in INCENTIVE_VERSIONS:
        raise ValueError(f"unknown incentive version: {incentive_version}")
    incumbent = agent._score(challenge.incumbent_params, holdout)
    incumbent_mae = float(incumbent.get("mae", float("nan")))
    windows = agent.holdout_windows(holdout)
    incumbent_windows = _window_scores(challenge.incumbent_params, windows)
    miners: List[Dict[str, Any]] = []

    for position, item in enumerate(responses):
        miner_id, response, latency_ms, completion_index = _unpack_response_item(item, position)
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
                "duplicate_distance": None,
                "duplicate_penalty": False,
                "duplicate_group_size": 1,
                "duplicate_group_budget": 0.0,
                "duplicate_credit_share": 1.0,
                "duplicate_adjustment": None,
                "duplicate_parameter_distance": None,
                "duplicate_output_rms": None,
                "params_fingerprint": None,
                "params": None,
                "analysis": None,
                "mae": None,
                "metrics": None,
                "latency_ms": latency_ms,
                "latency_score": _latency_score(latency_ms),
                "completion_index": completion_index,
                "overall_improvement": 0.0,
                "window_improvements": [],
                "quality_credit": 0.0,
                "raw_credit": 0.0,
            })
            continue

        scored = score_response(challenge, response, holdout)
        mae = None
        overall_improvement = 0.0
        window_improvements: List[Dict[str, Any]] = []
        quality_credit = 0.0
        fingerprint = None
        if scored["status"] == "scored" and scored["metrics"]:
            mae = float(scored["metrics"]["mae"])
            overall_improvement = max(0.0, incumbent_mae - mae) if math.isfinite(incumbent_mae) else 0.0
            window_improvements = _window_improvements(response.params, windows, incumbent_windows)
            quality_credit = _robust_window_credit(window_improvements)
            if incentive_version in {INCENTIVE_V04, INCENTIVE_V05}:
                quality_credit = min(quality_credit, overall_improvement)
            fingerprint = _params_fingerprint(response.params)
        miners.append({
            "miner_id": miner_id,
            "model": response.model,
            "status": scored["status"],
            "errors": scored["errors"],
            "response_sha256": scored["response_sha256"],
            "commitment_matches": scored["commitment_matches"],
            "duplicate_of": None,
            "duplicate_distance": None,
            "duplicate_penalty": False,
            "duplicate_group_size": 1,
            "duplicate_group_budget": quality_credit,
            "duplicate_credit_share": 1.0,
            "duplicate_adjustment": None,
            "duplicate_parameter_distance": None,
            "duplicate_output_rms": None,
            "params_fingerprint": fingerprint,
            "params": dict(response.params),
            "analysis": dict(response.analysis),
            "mae": mae,
            "metrics": scored["metrics"],
            "latency_ms": latency_ms,
            "latency_score": _latency_score(latency_ms),
            "completion_index": completion_index,
            "overall_improvement": overall_improvement,
            "window_improvements": window_improvements,
            "quality_credit": quality_credit,
            "raw_credit": 0.0,
        })

    prediction_vectors: Dict[int, List[float]] = {}
    if incentive_version == INCENTIVE_V05:
        for index, row in enumerate(miners):
            if row["status"] == "scored" and row["params"] is not None:
                prediction_vectors[index] = _holdout_prediction_vector(row["params"], holdout)

    if incentive_version == INCENTIVE_V05:
        for group in _duplicate_groups_nontransitive(miners, prediction_vectors):
            qualities = [miners[index]["quality_credit"] for index in group]
            group_budget = max(qualities, default=0.0)
            quality_total = sum(qualities)
            representative = miners[group[0]]
            for index in group:
                row = miners[index]
                row["duplicate_group_size"] = len(group)
                row["duplicate_group_budget"] = group_budget
                row["duplicate_credit_share"] = (
                    row["quality_credit"] / quality_total if quality_total > 0 else 0.0
                )
                if len(group) > 1:
                    row["duplicate_adjustment"] = "split_group_credit"
                if index == group[0]:
                    continue
                row["duplicate_of"] = representative["miner_id"]
                parameter_distance = _normalized_param_distance(row["params"], representative["params"])
                output_distance = _rms_vector_distance(prediction_vectors[index], prediction_vectors[group[0]])
                row["duplicate_distance"] = round(parameter_distance, 8)
                row["duplicate_parameter_distance"] = round(parameter_distance, 8)
                row["duplicate_output_rms"] = round(output_distance, 8)
    else:
        for group in _duplicate_groups(miners):
            if len(group) < 2:
                continue
            winner_index = min(group, key=lambda index: _duplicate_winner_key(miners[index]))
            winner = miners[winner_index]
            for index in group:
                if index == winner_index:
                    continue
                row = miners[index]
                row["duplicate_of"] = winner["miner_id"]
                row["duplicate_distance"] = round(
                    _normalized_param_distance(row["params"], winner["params"]), 8
                )
                row["duplicate_penalty"] = True
                row["errors"].append(
                    f"duplicate or near-duplicate parameters of {winner['miner_id']}"
                )

    for row in miners:
        if incentive_version == INCENTIVE_V05:
            duplicate_adjusted = row["duplicate_group_budget"] * row["duplicate_credit_share"]
        else:
            duplicate_adjusted = 0.0 if row["duplicate_penalty"] else row["quality_credit"]
        row["credit_before_latency"] = duplicate_adjusted
        row["latency_factor"] = round(_latency_factor(row["latency_ms"]), 8)
        row["raw_credit"] = duplicate_adjusted * row["latency_factor"]

    total_credit = sum(m["raw_credit"] for m in miners)
    weights: Dict[str, float] = {}
    for m in miners:
        weight = m["raw_credit"] / total_credit if total_credit else 0.0
        m["weight"] = round(weight, 8)
        weights[m["miner_id"]] = m["weight"]

    timestamps = [row["timestamp"] for row in holdout]
    incentive_rules: Dict[str, Any] = {
        "quality_credit": "max(0, median(incumbent_window_mae - miner_window_mae))",
        "holdout_window_count": len(windows),
        "zero_improvement": "zero quality credit; no participation weight",
        "duplicate_distance_threshold": NEAR_DUPLICATE_DISTANCE,
        "duplicate_distance_metric": "RMS parameter distance normalized by each parameter's bounded width",
        "latency_target_ms": LATENCY_TARGET_MS,
        "latency_weight": LATENCY_WEIGHT,
        "latency_rule": (
            "valid credit is multiplied by 0.9 + 0.1 * min(1, target_latency / measured_latency); "
            "unmeasured offline rows are neutral"
        ),
    }
    if incentive_version in {INCENTIVE_V04, INCENTIVE_V05}:
        incentive_rules["overall_accuracy_guard"] = (
            "quality credit is capped at the whole-period improvement; corrections that worsen overall error earn zero"
        )
    if incentive_version == INCENTIVE_V05:
        incentive_rules.update({
            "duplicate_grouping": (
                "non-transitive in roster order: each response is compared only with the first member "
                "of each existing group; zero-quality responses do not suppress nearby positive corrections"
            ),
            "duplicate_output_threshold_ugm3": OUTPUT_DUPLICATE_RMS_UGM3,
            "duplicate_output_metric": (
                "RMS difference between corrected holdout predictions; responses within this tolerance "
                "are behavioural duplicates even if their parameter vectors escape the parameter threshold"
            ),
            "duplicate_credit": (
                "each exact/near-duplicate group receives one pre-latency credit budget equal to the group's "
                "best quality credit, allocated across members in proportion to their own quality credit"
            ),
            "duplicate_penalty": "duplicate members share credit; no member is zeroed solely for duplication",
        })
        duplicate_note = (
            "exact and near-duplicate parameter vectors share one grouped pre-latency credit budget; "
            "no response is zeroed solely for duplication"
        )
    else:
        incentive_rules.update({
            "duplicate_group_winner": "lowest validator-measured latency, then completion order, then miner id",
            "duplicate_penalty": "non-winners in an exact/near-duplicate group receive zero credit",
        })
        duplicate_note = (
            "exact and near-duplicate parameter vectors receive one grouped credit; non-winners receive zero"
        )

    accuracy_notes = []
    if incentive_version in {INCENTIVE_V04, INCENTIVE_V05}:
        accuracy_notes.append(
            "quality credit is additionally capped at whole-period improvement, so improving most windows "
            "while worsening the full holdout earns nothing"
        )
    if incentive_version == INCENTIVE_V05:
        accuracy_notes.extend([
            (
                "duplicate grouping is non-transitive, preventing bridge responses from chaining "
                "distinct corrections together"
            ),
            (
                "duplicate detection compares corrected holdout predictions as well as parameters, so "
                "inactive-parameter jitter cannot escape grouping merely by crossing the parameter distance "
                "threshold"
            ),
            (
                "the fixed duplicate budget bounds copycat dilution within the detection threshold; cohort admission "
                "additionally uses one weight-bearing seat per declared operator because threshold evasion cannot be "
                "fully solved by scoring alone"
            ),
        ])

    return {
        "kind": "aeroloop-subnet-round-evidence",
        "protocol_version": challenge.protocol_version,
        "incentive_version": incentive_version,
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
        "incumbent_windows": incumbent_windows,
        "incentive_rules": incentive_rules,
        "economics": economics_block(
            buyer_revenue_usd=buyer_revenue_usd,
            token_emissions_value_usd=token_emissions_value_usd,
            registration_fees_usd=registration_fees_usd,
        ),
        "miners": miners,
        "weights": weights,
        "holdout_sha256": hashlib.sha256(
            canonical_json(holdout).encode("utf-8")
        ).hexdigest(),
        "holdout_reveal": holdout,
        "integrity_notes": [
            "post-cutoff holdout truth is validator-owned and absent from miner challenges",
            "holdout rows are revealed after scoring so the evidence bundle is self-contained",
            "hashes make the bundle tamper-evident but do not prove timing until anchored or published",
            duplicate_note,
            "zero improvement over the incumbent receives zero weight rather than a participation reward",
            (
                "economics block records buyer revenue explicitly (0.0 on testnet/local rounds) "
                "separately from token emissions and registration fees; the revenue-to-emissions "
                "ratio is null until both sides are measured"
            ),
            (
                "quality credit uses median improvement across chronological holdout windows "
                "to reduce single-window overfitting"
            ),
            "validator-measured latency is evidence and a weak cost proxy, not a trusted miner-reported value",
        ] + accuracy_notes + (
            ["fixture values are synthetic replay data, not measurements"]
            if challenge.synthetic else
            [
                "fixture values are real measurement series, not modelled or synthetic values",
                (
                    "this public historical fixture demonstrates scoring shape but is not a secure hidden holdout; "
                    "production rounds need future or private reference windows because public history can be looked up"
                ),
            ]
        ),
    }
