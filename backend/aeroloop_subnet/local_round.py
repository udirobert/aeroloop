"""Run the deterministic miner through the offline validator harness."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .fixtures import build_challenge
from .miner import solve_challenge
from .real_fixture import build_real_challenge
from .validator import evaluate_round


def run(out: str | None = None, fixture: str = "synthetic") -> dict:
    challenge, holdout = build_real_challenge() if fixture == "real" else build_challenge()
    first = solve_challenge(challenge)
    copycat = first.model_copy()
    evidence = evaluate_round(
        challenge,
        [("reference-heuristic", first), ("copycat", copycat)],
        holdout,
    )
    if out:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=None, help="write evidence JSON to this path")
    parser.add_argument("--fixture", choices=["synthetic", "real"], default="synthetic")
    args = parser.parse_args()
    result = run(args.out, fixture=args.fixture)
    print(json.dumps({
        "status": "ok",
        "challenge_id": result["challenge"]["challenge_id"],
        "weights": result["weights"],
        "out": args.out,
    }, indent=2, sort_keys=True))
