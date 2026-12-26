"""Offline synthetic comparisons only. Not imported by the scoring worker."""
from __future__ import annotations

import json
import os
from statistics import mean

from prediction import improved_v2

from .fixtures import build_challenge, deterministic_pairs
from .protocol import CorrectionResponse, with_commitment
from .real_fixture import IDENTITY_INCUMBENT_PARAMS
from .validator import NEAR_DUPLICATE_DISTANCE, _normalized_param_distance, evaluate_round


def shadow_shares(evidence: dict, operators: dict[str, str]) -> dict[str, float]:
    """Compare operators, not hotkeys. The roster is an assumption, not identity proof."""
    if evidence["synthetic"] is not True or evidence["incentive_version"] != "aeroloop-incentive/0.3":
        raise ValueError("expected synthetic v0.3 evidence")
    rows = evidence["miners"]
    ids = {row["miner_id"] for row in rows}
    if (not ids or len(ids) != len(rows) or ids != set(operators)
            or any(not name.strip() for name in operators.values())):
        raise ValueError("expected a complete operator roster with unique miner IDs")
    credits = dict.fromkeys(sorted(set(operators.values())), 0.0)
    candidates = []
    for row in rows:
        if row["status"] != "scored":
            continue
        # Require both robust window gains and a better full-period MAE.
        quality = min(row["quality_credit"], row["overall_improvement"])
        if quality > 0:
            candidates.append((-quality, row["miner_id"], row["params"]))

    # Keep one representative per known operator. Compare only to the best
    # member of each group, so an intermediate vector cannot chain two groups.
    selected = set()
    groups = []
    for negative_quality, miner, params in sorted(candidates):
        operator = operators[miner]
        if operator in selected:
            continue
        selected.add(operator)
        predictions = tuple(improved_v2(r["inputs"], params) for r in evidence["holdout_reveal"])
        for leader, outputs, members in groups:
            if (outputs == predictions
                    or _normalized_param_distance(params, leader) <= NEAR_DUPLICATE_DISTANCE):
                members[operator] = -negative_quality
                break
        else:
            groups.append((params, predictions, {operator: -negative_quality}))
    for _, _, members in groups:
        for operator, quality in members.items():
            credits[operator] = quality / len(members)
    total = sum(credits.values())
    return {operator: round(value / total, 8) if total else 0.0 for operator, value in credits.items()}


def comparison() -> dict:
    """Use a fixed, inspectable fixture. All times are hypothetical, not network measurements."""
    if os.getenv("TOURNAMENT_WINDOWS", "3") != "3":
        raise ValueError("unset TOURNAMENT_WINDOWS for the three-window fixture")
    challenge, holdout = build_challenge(deterministic_pairs(36))
    challenge = challenge.model_copy(update={
        "incumbent_params": dict(IDENTITY_INCUMBENT_PARAMS), "incumbent_version": "identity-synthetic",
    })

    def offset(bias: float, rain: float = 0.0) -> CorrectionResponse:
        return with_commitment(CorrectionResponse(
            challenge_id=challenge.challenge_id,
            params={**IDENTITY_INCUMBENT_PARAMS, "bias": bias, "precip_coef": rain},
        ))

    best, rival = offset(1.5), offset(0.75)
    regular = [("a", best, 200), ("b", rival, 300)]
    # Last third reverses the bias. A +2.5 correction gains 0.5 in two
    # windows, but loses 2.5 in the third and is harmful overall.
    reversal = [*holdout[:8], *[{**r, "actual": r["inputs"]["pm25_model"] - 1.5} for r in holdout[8:]]]
    cases = {
        "control": regular,
        "slow_a": [("a", best, 5000), regular[1]],
        "faster_identical": [*regular, ("c", best, 50)],
        "same_operator_variants": [*regular, ("a2", offset(1.2), 110), ("a3", offset(1.8), 120)],
        "identical_outputs_dry_weather": [*regular, ("c", offset(1.5, 1.0), 100)],
        "near_duplicate_bridge": [("a", best, 200), ("b", offset(1.1), 250), ("c", offset(1.3), 50)],
        "a_misses_round": [("a", None, 10000), regular[1]],
        "no_gain": [("a", offset(0), 200), ("b", offset(-1), 300)],
        "late_reversal": [("a", offset(2.5), 200), regular[1]],
    }
    results = {}
    for name, entries in cases.items():
        truth = reversal if name == "late_reversal" else holdout
        operators = {miner: miner[0] for miner, _, _ in entries}
        evidence = evaluate_round(challenge, entries, truth)
        current = dict.fromkeys(sorted(set(operators.values())), 0.0)
        for miner, weight in evidence["weights"].items():
            current[operators[miner]] += weight
        results[name] = {
            "v03": {op: round(value, 8) for op, value in current.items()},
            "shadow": shadow_shares(evidence, operators),
            "incumbent_mae": evidence["incumbent"]["mae"],
            "miners": [{
                "id": row["miner_id"], "operator": operators[row["miner_id"]],
                "status": row["status"], "mae": row["mae"], "latency_ms": row["latency_ms"],
                "v03_duplicate_of": row["duplicate_of"], "quality_credit": round(row["quality_credit"], 8),
            } for row in evidence["miners"]],
        }
    return {
        "synthetic": True, "active": False, "kind": "incentive-comparison-v1",
        "cases": results,
        "two_round_mean_a": {
            rule: round(mean(results[case][rule]["a"] for case in ("control", "a_misses_round")), 8)
            for rule in ("v03", "shadow")
        },
    }


if __name__ == "__main__":
    print(json.dumps(comparison(), indent=2, sort_keys=True, allow_nan=False))
