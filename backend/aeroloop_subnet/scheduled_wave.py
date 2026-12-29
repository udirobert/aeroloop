"""Gates and isolated scoring for explicitly enrolled, frozen testnet waves."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from .forward_aggregate import validate_forward_score
from .forward_proof import parse_time, verified_commitment
from .forward_round import DEFAULT_VALIDATOR_HOTKEY_SS58, load_round
from .forward_wave import score_forward_wave
from .validator import INCENTIVE_V03
from .validator_runner import load_miner_config

PLAN = Path(__file__).with_name("pilot-waves.json")
INPUT_FILES = ("round.json", "pretruth.json", "chain-anchor.json", "chain-recovery.json")


def load_plan(path: Path) -> list[dict]:
    waves = json.loads(path.read_bytes())
    if not isinstance(waves, list) or not waves:
        raise ValueError("expected a non-empty wave plan")
    seen_ids, seen_pins = set(), set()
    for wave in waves:
        wave_id = wave["id"]
        if not wave_id or wave_id in seen_ids:
            raise ValueError("missing or repeated wave id")
        seen_ids.add(wave_id)
        if not wave["rounds"] or not isinstance(wave["rounds"], dict):
            raise ValueError("each wave needs an explicit directory to SHA-256 mapping")
        for name, pin in wave["rounds"].items():
            if not name or name in (".", "..") or Path(name).name != name:
                raise ValueError("expected a single round directory name")
            if pin in seen_pins or len(pin) != 64 or bytes.fromhex(pin).hex() != pin:
                raise ValueError("repeated or invalid pretruth SHA-256")
            seen_pins.add(pin)
        wave["source"] = str((path.parent / wave["source"]).resolve())
    return waves


def inspect_wave(wave: dict, now: datetime) -> dict:
    """Check the entire cohort before any archive call, even on a retry."""
    root = Path(wave["source"])
    roster = load_miner_config(str(root / wave["miners"]))
    start = parse_time(wave["holdout_day"] + "T00:00:00Z")
    # The end timestamp labels the start of the last hourly measurement.
    available = start + timedelta(days=1)
    channels, ids = set(), set()
    for name, pin in wave["rounds"].items():
        directory = root / name
        state = load_round(directory)
        if state["status"] != "responses_collected" or (directory / "score.json").exists():
            raise ValueError(f"{name}: expected frozen, not previously scored, source")
        proof = verified_commitment(directory, state)
        if (proof["network"], proof["netuid"], proof["mechid"], proof["hotkey"]) != (
            "test", 778, 0, DEFAULT_VALIDATOR_HOTKEY_SS58,
        ):
            raise ValueError(f"{name}: wrong chain or validator")
        if proof["channel"] in channels or state["round_id"] in ids:
            raise ValueError(f"{name}: duplicate channel or round id")
        channels.add(proof["channel"])
        ids.add(state["round_id"])
        if state["pretruth"]["sha256"] != pin or state["miners"] != roster:
            raise ValueError(f"{name}: frozen input or roster differs from plan")
        timing = state["timing"]
        if (parse_time(timing["holdout_start"]) != start
                or parse_time(timing["holdout_end"]) != available - timedelta(hours=1)
                or parse_time(timing["response_deadline"]) >= start):
            raise ValueError(f"{name}: inconsistent holdout window")
        if (state.get("weather") or {}).get("mode", "neutral-placeholder") != wave["weather"]:
            raise ValueError(f"{name}: wrong weather mode")
    return {
        "id": wave["id"],
        "status": "WAITING_FOR_TRUTH" if now < available else "READY_TO_SCORE",
        "not_before": available.isoformat(),
        "round_count": len(ids),
    }


def attempt_wave(wave: dict, cached: dict[str, dict], now: datetime) -> tuple[dict, dict, dict | None]:
    """Return the attempt report, checkpoint scores and unsigned proposal. Never edit source bundles."""
    if set(cached) - wave["rounds"].keys():
        raise ValueError("unexpected cached score")
    with TemporaryDirectory(prefix="aeroloop-wave-") as temp:
        root = Path(temp)
        directories = []
        for name in wave["rounds"]:
            source = Path(wave["source"]) / name
            directory = root / name
            directory.mkdir()
            directories.append(directory)
            for filename in INPUT_FILES:
                if (source / filename).is_file():
                    (directory / filename).write_bytes((source / filename).read_bytes())

        # Validate the actual snapshot the runner will read, not a prior view of its source.
        snapshot = {**wave, "source": str(root), "miners": str(Path(wave["source"]) / wave["miners"])}
        if inspect_wave(snapshot, now)["status"] != "READY_TO_SCORE":
            raise ValueError("holdout is not complete")
        for name, score in cached.items():
            errors = validate_forward_score(root / name, score)
            if errors:
                raise ValueError(f"{name}: invalid checkpoint: {errors}")
            (root / name / "score.json").write_text(json.dumps(score, allow_nan=False))

        report, proposal = score_forward_wave(
            directories, max_attempts=1, set_weights=False,
            incentive_version=wave.get("incentive_version", INCENTIVE_V03),
        )
        scores = {}
        for directory in directories:
            path = directory / "score.json"
            if path.is_file():
                scores[directory.name] = json.loads(path.read_bytes())
        for attempt in report["attempts"]:
            for row in attempt["rows"]:
                row["round_dir"] = Path(row["round_dir"]).name
        report["round_dirs"] = list(wave["rounds"])
        if proposal is not None:
            if (set(scores) != set(wave["rounds"]) or proposal["round_count"] != len(scores)
                    or proposal.get("chain") or proposal["synthetic"]):
                raise ValueError("unexpected or incomplete local aggregate")
            for row in proposal["rounds"]:
                row["round_dir"] = Path(row["round_dir"]).name
            weights = proposal["weights"]
            if not weights or any(not math.isfinite(value) or value < 0 for value in weights.values()):
                raise ValueError("invalid aggregate weights")
        return report, scores, proposal
