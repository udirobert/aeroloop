"""Aggregate independently scored forward rounds into one weight decision.

Each input round must already be a scored commit-before-truth forward round.
The aggregation deliberately gives each round equal influence: normalize positive
raw credit within that round, then average those shares across rounds. This
prevents a high-error site or window from dominating merely because its error
scale is larger.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .chain import set_weights_from_evidence, weights_by_uid
from .chain_round import _exception_fields, _extrinsic_fields, _uid_map
from .forward_proof import verified_commitment
from .validator import economics_block
from .validator_runner import load_miner_config, write_evidence

AGGREGATE_KIND = "aeroloop-subnet-forward-aggregate-v1"
AGGREGATE_INCENTIVE_VERSION = "aeroloop-incentive/0.3+forward-multi-round/0.1"


def _read_json(path: Path) -> Dict[str, Any]:
    doc = json.loads(path.read_text())
    if not isinstance(doc, dict):
        raise ValueError(f"expected JSON object in {path}")
    return doc


def validate_forward_score(round_dir: str | Path, evidence: Dict[str, Any]) -> List[str]:
    """Return integrity errors for one scored forward-round evidence bundle."""
    errors: List[str] = []
    forward = evidence.get("forward_round") or {}
    if forward.get("commit_before_truth") is not True:
        errors.append("missing commit_before_truth forward-round marker")
    pretruth = forward.get("pretruth") or {}
    anchor = pretruth.get("bittensor_channel_commitment") or {}
    if not anchor.get("extrinsic_id"):
        errors.append("missing Bittensor channel-commitment extrinsic")

    try:
        verified_commitment(round_dir, forward)
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
    return errors


def load_validated_scores(round_dirs: List[str | Path]) -> List[Dict[str, Any]]:
    if not round_dirs:
        raise ValueError("at least one round directory is required")
    documents: List[Dict[str, Any]] = []
    for round_dir_value in round_dirs:
        round_dir = Path(round_dir_value)
        path = round_dir / "score.json"
        if not path.exists():
            raise ValueError(f"missing scored forward-round evidence: {path}")
        evidence = _read_json(path)
        errors = validate_forward_score(round_dir, evidence)
        if errors:
            raise ValueError(f"{round_dir} failed forward-round integrity validation: {'; '.join(errors)}")
        evidence["_round_dir"] = str(round_dir)
        documents.append(evidence)
    return documents


def aggregate_forward_scores(
    round_dirs: List[str | Path],
    *,
    set_weights: bool = False,
    miners_config: Optional[str] = None,
    netuid: Optional[int] = None,
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
) -> Dict[str, Any]:
    documents = load_validated_scores(round_dirs)
    round_ids = [doc["forward_round"]["round_id"] for doc in documents]
    if len(round_ids) != len(set(round_ids)):
        raise ValueError("forward round ids must be unique in an aggregate")
    miner_ids = sorted({row["miner_id"] for doc in documents for row in doc.get("miners", [])})
    if not miner_ids:
        raise ValueError("scored rounds contain no miner rows")

    round_rows: List[Dict[str, Any]] = []
    aggregate_rows: Dict[str, Dict[str, Any]] = {
        miner_id: {
            "miner_id": miner_id,
            "round_shares": {},
            "round_raw_credits": {},
            "round_statuses": {},
            "positive_rounds": 0,
        }
        for miner_id in miner_ids
    }

    for index, doc in enumerate(documents):
        forward = doc["forward_round"]
        rows = {row["miner_id"]: row for row in doc.get("miners", [])}
        raw_credits = {
            miner_id: max(0.0, float((rows.get(miner_id) or {}).get("raw_credit") or 0.0))
            for miner_id in miner_ids
        }
        positive_total = sum(raw_credits.values())
        shares = {
            miner_id: (raw_credits[miner_id] / positive_total if positive_total > 0 else 0.0)
            for miner_id in miner_ids
        }
        for miner_id in miner_ids:
            aggregate = aggregate_rows[miner_id]
            round_id = forward["round_id"]
            aggregate["round_shares"][round_id] = round(shares[miner_id], 8)
            aggregate["round_raw_credits"][round_id] = round(raw_credits[miner_id], 8)
            aggregate["round_statuses"][round_id] = (rows.get(miner_id) or {}).get("status") or "missing"
            if shares[miner_id] > 0:
                aggregate["positive_rounds"] += 1
        pretruth = forward["pretruth"]
        anchor = pretruth["bittensor_channel_commitment"]
        round_rows.append({
            "round_index": index,
            "round_id": forward["round_id"],
            "round_dir": doc["_round_dir"],
            "subject": forward.get("subject") or doc.get("subject"),
            "reference": forward.get("reference") or doc.get("reference"),
            "timing": forward.get("timing"),
            "pretruth_sha256": pretruth.get("sha256"),
            "anchor_extrinsic": anchor.get("extrinsic_id"),
            "anchor_chain_timestamp": anchor.get("chain_timestamp"),
            "round_weights": doc.get("weights"),
            "positive_raw_credit_total": round(positive_total, 8),
        })

    round_count = len(documents)
    miner_rows: List[Dict[str, Any]] = []
    mean_shares: Dict[str, float] = {}
    for miner_id in miner_ids:
        aggregate = aggregate_rows[miner_id]
        mean_share = sum(aggregate["round_shares"].values()) / round_count
        mean_shares[miner_id] = mean_share
        miner_rows.append({
            **aggregate,
            "mean_round_share": round(mean_share, 8),
            "positive_round_fraction": round(aggregate["positive_rounds"] / round_count, 8),
        })
    total_mean = sum(mean_shares.values())
    weights = {
        miner_id: round(mean_shares[miner_id] / total_mean, 8) if total_mean > 0 else 0.0
        for miner_id in miner_ids
    }

    round_versions = {str(doc.get("incentive_version")) for doc in documents}
    if len(round_versions) != 1:
        raise ValueError("forward rounds in one aggregate must share a single incentive version")
    round_version = next(iter(round_versions))

    # Economics aggregate only when every round recorded it; historical
    # rounds predating the economics block stay explicitly unrecorded
    # (buyer revenue shown as 0.0 recorded, never presented as measured).
    econ_docs = [doc.get("economics") for doc in documents]
    if all(isinstance(e, dict) for e in econ_docs):
        def _sum_or_none(key: str) -> Optional[float]:
            vals = [e.get(key) for e in econ_docs]  # type: ignore[union-attr]
            return sum(vals) if all(isinstance(v, (int, float)) for v in vals) else None

        emissions_total = _sum_or_none("token_emissions_value_usd")
        fees_total = _sum_or_none("registration_fees_usd")
        economics = economics_block(
            buyer_revenue_usd=_sum_or_none("buyer_revenue_usd") or 0.0,
            token_emissions_value_usd=emissions_total,
            registration_fees_usd=fees_total,
        )
        economics["input_rounds_with_economics"] = len(documents)
    else:
        economics = economics_block()
        economics["input_rounds_with_economics"] = sum(
            1 for e in econ_docs if isinstance(e, dict))
        economics["basis_note"] = (
            "some input rounds predate economics recording; buyer revenue "
            "for those rounds is unrecorded (0.0 recorded, not measured)"
        )
    evidence: Dict[str, Any] = {
        "kind": AGGREGATE_KIND,
        "incentive_version": round_version + "+forward-multi-round/0.1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "synthetic": any(bool(doc.get("synthetic")) for doc in documents),
        "round_count": round_count,
        "aggregation_rule": {
            "within_round": "use raw_credit after median-window quality, duplicate, validity, and latency rules",
            "across_rounds": (
                "normalize positive raw credit within each round, assign zero for missing/non-positive participation, "
                "then take the unweighted mean across rounds"
            ),
            "final_weights": "normalize mean round shares across miners",
            "why_equal_round_influence": (
                "equal round influence prevents a high-error site or window from dominating "
                "only because its error scale is larger"
            ),
        },
        "rounds": round_rows,
        "miners": miner_rows,
        "weights": weights,
        "economics": economics,
        "integrity_notes": [
            "every input round was independently validated as commit-before-truth before aggregation",
            "pretruth hashes were rechecked against the files on disk before aggregation",
            "rounds without a qualifying Bittensor channel commitment are refused rather than silently included",
            "equal round influence is an aggregation choice, not a claim that all sites have equal physical difficulty",
        ],
    }

    if set_weights:
        if netuid is None:
            raise ValueError("--netuid is required when --set-weights is used")
        if not miners_config:
            raise ValueError("--miners is required when --set-weights is used")
        uid_map = _uid_map(load_miner_config(miners_config))
        chain_evidence: Dict[str, Any] = {"netuid": netuid, "weights_submitted": False}
        try:
            chain_evidence["uid_weights"] = weights_by_uid(evidence, uid_map)
            result = set_weights_from_evidence(
                evidence,
                uid_map,
                netuid,
                wallet=wallet,
                hotkey=validator_hotkey,
                network="test",
            )
        except Exception as exc:
            chain_evidence["set_weights_exception"] = _exception_fields(exc)
        else:
            chain_evidence["weights_submitted"] = bool(getattr(result, "success", False))
            chain_evidence["set_weights_result"] = _extrinsic_fields(result)
        evidence["chain"] = chain_evidence

    return evidence


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--round-dir", action="append", required=True,
        help="scored forward round directory; repeat for each round",
    )
    parser.add_argument("--out", required=True)
    parser.add_argument("--miners", help="miner chain config JSON, required with --set-weights")
    parser.add_argument("--set-weights", action="store_true")
    parser.add_argument("--netuid", type=int)
    parser.add_argument("--wallet", default="aeroloop-test-owner")
    parser.add_argument("--validator-hotkey", default="owner")
    args = parser.parse_args()

    evidence = aggregate_forward_scores(
        args.round_dir,
        set_weights=args.set_weights,
        miners_config=args.miners,
        netuid=args.netuid,
        wallet=args.wallet,
        validator_hotkey=args.validator_hotkey,
    )
    write_evidence(evidence, args.out)
    print(json.dumps({
        "status": "ok",
        "out": args.out,
        "round_count": evidence["round_count"],
        "weights": evidence["weights"],
        "chain": evidence.get("chain"),
    }, indent=2, sort_keys=True))
    if args.set_weights and not evidence.get("chain", {}).get("weights_submitted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
