"""Run a local solver on six public practice cases, without connecting to miners."""
from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from miner_starter import solve
from prediction import improved_v2

from .pilot_results import historical_split
from .protocol import CorrectionChallenge, CorrectionResponse
from .scheduled_wave import PLAN, inspect_wave, load_plan
from .validator import evaluate_round


def trial(solver: Callable[[CorrectionChallenge], CorrectionResponse]) -> dict:
    if os.getenv("TOURNAMENT_WINDOWS", "3") != "3":
        raise ValueError("practice uses three validation windows; unset TOURNAMENT_WINDOWS")
    wave = next(w for w in load_plan(PLAN) if w["id"] == "wave-2")
    inspect_wave(wave, datetime.now(timezone.utc))
    cases = []
    for name in wave["rounds"]:
        frozen = json.loads((Path(wave["source"]) / name / "pretruth.json").read_bytes())
        challenge, test = historical_split(frozen)
        # A user solver may mutate its argument; keep an independent scoring copy.
        response = solver(challenge.model_copy(deep=True))
        result = evaluate_round(challenge, [("practice", response)], test)["miners"][0]
        if result["status"] != "scored" or not response.model.strip():
            raise ValueError(f"{name}: invalid solver response or commitment")
        key = challenge.species.lower() + "_subject"
        raw = mean(abs(r["inputs"][key] - r["actual"]) for r in test)
        corrected = mean(abs(improved_v2(r["inputs"], response.params) - r["actual"]) for r in test)
        cases.append({
            "species": challenge.species, "sensor": frozen["subject"]["uid"],
            "station": frozen["reference"]["station"], "model": response.model,
            "tune_hours": len(challenge.tune), "test_hours": len(test),
            "raw_mae": round(raw, 4), "corrected_mae": round(corrected, 4),
            "mae_gain": round(raw - corrected, 4), "quality_credit": round(result["quality_credit"], 4),
            "response_sha256": result["response_sha256"],
        })
    return {
        "kind": "historical-practice", "competition_evidence": False,
        "fit_days_utc": "2026-12-19 to 2026-12-22", "test_days_utc": "2026-12-23 to 2026-12-24",
        "cases": cases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the full practice results")
    args = parser.parse_args()
    result = trial(solve)
    if args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
        return
    print("Historical practice only | 19-22 Dec fit, 23-24 Dec 2026 test (UTC)")
    print("MAE in ug/m3. Positive gain beats raw. No competition weights.")
    print("Species  Sensor       Hours      Raw    Yours     Gain  Quality credit")
    for row in result["cases"]:
        print(f"{row['species']:<8} {row['sensor']:<10} {row['test_hours']:>6} "
              f"{row['raw_mae']:>8.2f} {row['corrected_mae']:>8.2f} {row['mae_gain']:>+8.2f} "
              f"{row['quality_credit']:>15.3f}")


if __name__ == "__main__":
    main()
