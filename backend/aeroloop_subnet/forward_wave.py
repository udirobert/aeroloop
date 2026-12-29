"""Score a wave of forward rounds, then aggregate one weight decision.

The runner is deliberately conservative: individual rounds are scored locally
without setting weights, and only a fully scored wave is passed to the aggregate
validator. Retries are useful because sensor.community's daily archive files can
lag the end of the scoring window.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .forward_aggregate import aggregate_forward_scores
from .forward_round import score_round
from .validator import INCENTIVE_V03
from .validator_runner import write_evidence

WAVE_REPORT_KIND = "aeroloop-subnet-forward-wave-report-v1"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def round_is_scored(round_dir: str | Path) -> bool:
    return (Path(round_dir) / "score.json").exists()


def score_forward_wave(
    round_dirs: List[str | Path],
    *,
    miners_config: Optional[str] = None,
    netuid: Optional[int] = None,
    set_weights: bool = False,
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    max_attempts: int = 1,
    retry_delay_seconds: float = 900.0,
    incentive_version: str = INCENTIVE_V03,
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    if not round_dirs:
        raise ValueError("at least one round directory is required")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")

    attempts: List[Dict[str, Any]] = []
    for attempt_index in range(1, max_attempts + 1):
        rows: List[Dict[str, Any]] = []
        for round_dir_value in round_dirs:
            round_dir = Path(round_dir_value)
            row: Dict[str, Any] = {"round_dir": str(round_dir)}
            if round_is_scored(round_dir):
                row["status"] = "already_scored"
            else:
                try:
                    evidence = score_round(
                        round_dir,
                        incentive_version=incentive_version,
                        wallet=wallet,
                        validator_hotkey=validator_hotkey,
                    )
                except Exception as exc:
                    row.update({
                        "status": "error",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    })
                else:
                    row.update({
                        "status": "scored",
                        "round_id": evidence.get("forward_round", {}).get("round_id"),
                        "weights": evidence.get("weights"),
                    })
            rows.append(row)
        attempts.append({
            "attempt": attempt_index,
            "started_or_completed_at": utcnow_iso(),
            "rows": rows,
        })
        if all(round_is_scored(round_dir) for round_dir in round_dirs):
            break
        if attempt_index < max_attempts and retry_delay_seconds > 0:
            time.sleep(retry_delay_seconds)

    all_scored = all(round_is_scored(round_dir) for round_dir in round_dirs)
    report: Dict[str, Any] = {
        "kind": WAVE_REPORT_KIND,
        "generated_at": utcnow_iso(),
        "round_dirs": [str(round_dir) for round_dir in round_dirs],
        "max_attempts": max_attempts,
        "retry_delay_seconds": retry_delay_seconds,
        "attempts": attempts,
        "all_rounds_scored": all_scored,
    }
    if not all_scored:
        report["status"] = "incomplete_waiting_for_archives_or_error_resolution"
        return report, None

    try:
        aggregate = aggregate_forward_scores(
            round_dirs,
            set_weights=set_weights,
            miners_config=miners_config,
            netuid=netuid,
            wallet=wallet,
            validator_hotkey=validator_hotkey,
        )
    except Exception as exc:
        report.update({
            "status": "aggregation_failed",
            "aggregation_error_type": type(exc).__name__,
            "aggregation_error": str(exc),
        })
        return report, None
    report.update({
        "status": "scored_and_aggregated",
        "round_count": aggregate.get("round_count"),
        "aggregate_weights": aggregate.get("weights"),
        "chain": aggregate.get("chain"),
    })
    return report, aggregate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round-dir", action="append", required=True)
    parser.add_argument("--out", required=True, help="write aggregate evidence here when all rounds score")
    parser.add_argument("--report-out", help="write the wave retry/status report here")
    parser.add_argument("--miners", help="miner chain config JSON, required with --set-weights")
    parser.add_argument("--set-weights", action="store_true")
    parser.add_argument("--netuid", type=int)
    parser.add_argument("--wallet", default="aeroloop-test-owner")
    parser.add_argument("--validator-hotkey", default="owner")
    parser.add_argument("--max-attempts", type=int, default=1)
    parser.add_argument("--retry-delay-seconds", type=float, default=900.0)
    args = parser.parse_args()

    report_out = args.report_out or (args.out + ".report.json")
    report, aggregate = score_forward_wave(
        args.round_dir,
        miners_config=args.miners,
        netuid=args.netuid,
        set_weights=args.set_weights,
        wallet=args.wallet,
        validator_hotkey=args.validator_hotkey,
        max_attempts=args.max_attempts,
        retry_delay_seconds=args.retry_delay_seconds,
    )
    if aggregate is not None:
        write_evidence(aggregate, args.out)
    write_evidence(report, report_out)
    print(json.dumps({
        "status": report["status"],
        "report_out": report_out,
        "aggregate_out": args.out if aggregate is not None else None,
        "weights": report.get("aggregate_weights"),
        "chain": report.get("chain"),
    }, indent=2, sort_keys=True))
    if report["status"] != "scored_and_aggregated":
        raise SystemExit(2)
    if args.set_weights and not report.get("chain", {}).get("weights_submitted"):
        raise SystemExit(3)


if __name__ == "__main__":
    main()
