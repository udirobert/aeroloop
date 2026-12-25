"""Legible adversarial incentive matrix for the v0.3 mechanism.

Each case is evaluated as a baseline-vs-case pair on the deterministic synthetic
fixture. The point is not to benchmark model quality; it is to show exactly how
the incentive rules treat copycats, invalid responses, zero improvement, poor
holdout performance, latency, and transport failure.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from .fixtures import build_challenge
from .miner import solve_challenge
from .protocol import CorrectionResponse, with_commitment
from .validator import evaluate_round
from .validator_runner import write_evidence


def _mutated(response: CorrectionResponse, **changes: Any) -> CorrectionResponse:
    changes["commitment_sha256"] = ""
    return with_commitment(response.model_copy(update=changes))


def _row(case: str, baseline: Dict[str, Any], subject: Dict[str, Any], notes: str) -> Dict[str, Any]:
    return {
        "case": case,
        "subject_status": subject["status"],
        "subject_mae": subject["mae"],
        "baseline_weight": baseline["weight"],
        "subject_weight": subject["weight"],
        "subject_quality_credit": subject["quality_credit"],
        "subject_raw_credit": subject["raw_credit"],
        "duplicate_of": subject["duplicate_of"],
        "duplicate_penalty": subject["duplicate_penalty"],
        "duplicate_distance": subject["duplicate_distance"],
        "latency_ms": subject["latency_ms"],
        "latency_factor": subject["latency_factor"],
        "errors": subject["errors"],
        "notes": notes,
    }


def evaluate_adversarial_cases() -> Dict[str, Any]:
    challenge, holdout = build_challenge()
    baseline_response = solve_challenge(challenge)
    conservative_response = solve_challenge(challenge, strategy="conservative")
    near_params = dict(baseline_response.params)
    near_params["bias"] += 0.001
    poor_params = dict(baseline_response.params)
    poor_params.update({"scale": 1.8, "bias": 9.0})

    cases: List[Tuple[str, Any, int, str]] = [
        (
            "exact_copycat",
            baseline_response.model_copy(),
            500,
            "byte-identical parameters/commitment; baseline is faster, so the copycat receives zero",
        ),
        (
            "near_copycat",
            _mutated(baseline_response, params=near_params),
            500,
            "epsilon-changed parameter vector inside the normalized duplicate threshold",
        ),
        (
            "incumbent_repeat",
            _mutated(baseline_response, params=dict(challenge.incumbent_params)),
            100,
            "valid response but no improvement over the committed incumbent",
        ),
        (
            "poor_holdout",
            _mutated(baseline_response, params=poor_params),
            100,
            "valid but worse than the incumbent on post-cutoff rows",
        ),
        (
            "malformed_commitment",
            baseline_response.model_copy(update={"commitment_sha256": "0" * 64}),
            100,
            "response payload is structurally valid but its commitment hash does not match",
        ),
        (
            "transport_failure",
            RuntimeError("simulated timeout"),
            10_000,
            "unreachable or timed-out miner remains visible with zero credit",
        ),
        (
            "slow_valid_response",
            conservative_response,
            5_000,
            "valid independent response; latency reduces but does not erase correction-quality credit",
        ),
    ]

    rows: List[Dict[str, Any]] = []
    pair_evidence: Dict[str, Any] = {}
    for case, subject_response, latency_ms, notes in cases:
        responses = [
            ("baseline", baseline_response, 100, 0),
            (case, subject_response, latency_ms, 1),
        ]
        evidence = evaluate_round(challenge, responses, holdout)
        by_miner = {row["miner_id"]: row for row in evidence["miners"]}
        rows.append(_row(case, by_miner["baseline"], by_miner[case], notes))
        pair_evidence[case] = {
            "weights": evidence["weights"],
            "miners": evidence["miners"],
        }

    return {
        "kind": "aeroloop-subnet-adversarial-incentive-matrix",
        "incentive_version": "aeroloop-incentive/0.3",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "fixture": {
            "kind": "deterministic synthetic replay fixture",
            "synthetic": True,
            "integrity_note": "values are synthetic replay data, not measurements",
            "challenge_id": challenge.challenge_id,
        },
        "baseline": {
            "miner_id": "baseline",
            "model": baseline_response.model,
            "latency_ms": 100,
            "params": baseline_response.params,
        },
        "matrix": rows,
        "pair_evidence": pair_evidence,
        "reading_guide": [
            "subject_weight is the weight received by the adversarial case in a two-miner pair with the baseline",
            "zero quality credit means no rewardable improvement even if the response is syntactically valid",
            "duplicate non-winners receive zero regardless of correction quality",
            "malformed commitments and transport failures fail closed to zero and remain visible",
            "latency is a small multiplier on valid credit, not a substitute for correction quality",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    matrix = evaluate_adversarial_cases()
    write_evidence(matrix, args.out)
    print(json.dumps({
        "status": "ok",
        "out": args.out,
        "cases": {row["case"]: row["subject_weight"] for row in matrix["matrix"]},
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
