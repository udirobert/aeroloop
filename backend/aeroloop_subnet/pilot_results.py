"""Offline inputs for the pilot report and per-wave standings. Never fetch truth."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

from miner_starter import fit
from prediction import improved_v2

from .forward_aggregate import aggregate_forward_scores
from .forward_proof import parse_time, verified_commitment
from .forward_round import _response_items, load_round
from .protocol import CorrectionChallenge, canonical_json
from .scheduled_wave import INPUT_FILES, PLAN, inspect_wave, load_plan
from .validator import evaluate_round

ACTION_LEVEL = 190


def _hours(rows: list, frozen: dict, start: datetime, hours: int) -> None:
    if not math.ceil(hours * 0.75) <= len(rows) <= hours:
        raise ValueError("insufficient aligned hours")
    previous = None
    for row in rows:
        ts = parse_time(row["timestamp"])
        inputs = row["inputs"]
        key = frozen["species"].lower() + "_subject"
        if (not start <= ts < start + timedelta(hours=hours) or ts.minute or ts.second or ts.microsecond
                or (previous is not None and ts <= previous)
                or inputs["timestamp"] != row["timestamp"] or row["station_id"] != frozen["subject"]["uid"]
                or inputs["reference_station"] != frozen["reference"]["station"]
                or inputs.get("subject_source") != "archive.sensor.community"
                or any(type(v) not in (float, int) or not math.isfinite(v)
                       for v in (inputs[key], row["actual"], inputs["wind_speed"],
                                 inputs["precipitation"], inputs["humidity"]))
                or any(k != key and k in inputs for k in ("pm25_subject", "pm10_subject", "pm25_model", "pm10_model"))):
            raise ValueError("inconsistent hourly observations")
        previous = ts


def _errors(values: list[float], reference: list[float]) -> dict:
    pairs = list(zip(values, reference, strict=True))
    return {
        "mae": mean(abs(v - r) for v, r in pairs),
        "missed": sum(v < ACTION_LEVEL <= r for v, r in pairs),
        "false_alarms": sum(r < ACTION_LEVEL <= v for v, r in pairs),
    }


def historical_split(frozen: dict) -> tuple[CorrectionChallenge, list]:
    """Split the public December tune data, never the competition holdout."""
    challenge = CorrectionChallenge.model_validate(frozen["challenge"])
    if challenge.synthetic or challenge.species != frozen["species"]:
        raise ValueError("expected matching measured series")
    start = parse_time("2026-12-19T00:00:00Z")
    split = start + timedelta(days=4)
    tune = frozen["challenge"]["tune"]
    train = [row for row in tune if parse_time(row["timestamp"]) < split]
    test = [row for row in tune if parse_time(row["timestamp"]) >= split]
    _hours(train, frozen, start, 96)
    _hours(test, frozen, split, 48)
    training = CorrectionChallenge.model_validate({
        **frozen["challenge"], "tune": train, "tune_cutoff": train[-1]["timestamp"],
        "challenge_id": "practice-" + frozen["round_id"],
        "data_source": "Public historical replay: Sensor.Community and RIVM, not a live challenge",
    })
    return training, test


def historical_site(frozen: dict) -> dict:
    """A retrospective PM10 replay, not a score for the frozen responses."""
    training, test = historical_split(frozen)
    if training.species != "PM10":
        raise ValueError("expected measured PM10")
    params = fit(training)
    raw = [row["inputs"]["pm10_subject"] for row in test]
    ref = [row["actual"] for row in test]
    corrected = [improved_v2(row["inputs"], params) for row in test]
    return {
        "sensor": frozen["subject"]["uid"], "station": frozen["reference"]["station"],
        "training_hours": len(training.tune), "bias": params["bias"],
        "raw": _errors(raw, ref), "corrected": _errors(corrected, ref),
        "events": sum(v >= ACTION_LEVEL for v in ref), "peak": max(ref),
        "hours": [[row["timestamp"], r, c, v] for row, r, c, v in zip(test, raw, corrected, ref, strict=True)],
    }


def _replay(directory: Path, frozen: dict, score: dict, start: datetime, now: datetime) -> dict:
    forward = score["forward_round"]
    end = start + timedelta(days=1)
    source = forward["holdout_source"]
    retrieved = parse_time(source["retrieved_at"])
    if not end <= retrieved <= now or score["synthetic"] is not False:
        raise ValueError("not a completed measured holdout")
    holdout = score["holdout_reveal"]
    _hours(holdout, frozen, start, 24)
    if (source["expected_hours"] != 24 or source["row_count"] != len(holdout)
            or source["coverage"] != round(len(holdout) / 24, 6)):
        raise ValueError("inconsistent reported coverage")
    challenge = CorrectionChallenge.model_validate(frozen["challenge"])
    replay = evaluate_round(challenge, _response_items({"pretruth_responses": frozen["responses"]}), holdout)
    for field in ("kind", "synthetic", "challenge_sha256", "holdout_sha256", "challenge",
                  "incentive_version", "miners", "incumbent", "weights"):
        if canonical_json(score[field]) != canonical_json(replay[field]):
            raise ValueError(f"{directory.name}: score replay differs on {field}")
    return replay


def reviewed_results(wave: dict, review: Path, now: datetime) -> tuple[dict, list]:
    """Replay the whole reviewed export before showing any ranks or forward error metrics."""
    details = []
    start = parse_time(wave["holdout_day"] + "T00:00:00Z")
    if inspect_wave(wave, now)["status"] != "READY_TO_SCORE":
        raise ValueError("holdout not closed")
    with TemporaryDirectory() as tmp:
        directories = []
        for name in wave["rounds"]:
            directory = Path(tmp) / name
            directory.mkdir()
            directories.append(directory)
            for filename in INPUT_FILES:
                source = Path(wave["source"]) / name / filename
                if source.is_file():
                    (directory / filename).write_bytes(source.read_bytes())
            frozen = json.loads((directory / "pretruth.json").read_bytes())
            data = (review / name / "score.json").read_bytes()
            (directory / "score.json").write_bytes(data)
            replay = _replay(directory, frozen, json.loads(data), start, now)
            if frozen["species"] == "PM10":
                rows = replay["holdout_reveal"]
                ref = [r["actual"] for r in rows]
                details.append({
                    "sensor": frozen["subject"]["uid"], "hours": len(rows),
                    "events": sum(v >= ACTION_LEVEL for v in ref),
                    "raw": _errors([r["inputs"]["pm10_subject"] for r in rows], ref),
                    "miners": {m["miner_id"]: _errors([improved_v2(r["inputs"], m["params"]) for r in rows], ref)
                               for m in replay["miners"] if m["mae"] is not None},
                })
        aggregate = aggregate_forward_scores(directories)
        for row in aggregate["rounds"]:
            row["round_dir"] = Path(row["round_dir"]).name
        saved = json.loads((review / "aggregate.json").read_bytes())
        for key in ("kind", "synthetic", "incentive_version", "round_count", "rounds", "miners", "weights"):
            if canonical_json(saved[key]) != canonical_json(aggregate[key]):
                raise ValueError("aggregate differs from replay")
        return aggregate, details


def report_data(root: Path) -> dict:
    """Treat only deliberately promoted review directories as candidates for publication."""
    sites, waves, forward = [], [], []
    now = datetime.now(timezone.utc)
    for wave in load_plan(PLAN):
        wave["source"] = str(root / "submission" / Path(wave["source"]).name)
        inspect_wave(wave, now)
        counts = {}
        for name in wave["rounds"]:
            directory = Path(wave["source"]) / name
            frozen = json.loads((directory / "pretruth.json").read_bytes())
            for item in frozen["responses"]:
                miner = item["miner_id"]
                ok = item["status"] == "response" and item["admissible_before_deadline"] is True
                counts[miner] = counts.get(miner, 0) + int(ok)
            if frozen["species"] == "PM10":
                proof = verified_commitment(directory, load_round(directory))
                sites.append({**historical_site(frozen), "anchor": proof["chain_timestamp"],
                              "directory": name, "digest": wave["rounds"][name]})
        review = root / "submission" / "reviewed-waves" / wave["id"]
        rows = [{"miner": miner, "responses": counts[miner], "weight": None, "positive": None}
                for miner in sorted(counts)]
        status = "pending"
        if review.exists():
            aggregate, details = reviewed_results(wave, review, now)
            forward.extend(details)
            for row in rows:
                row["weight"] = aggregate["weights"][row["miner"]]
                row["positive"] = next(m["positive_rounds"] for m in aggregate["miners"]
                                       if m["miner_id"] == row["miner"])
            rows.sort(key=lambda r: -r["weight"])
            status = "ranked" if any(r["weight"] for r in rows) else "no_credit"
        waves.append({"id": wave["id"], "day": wave["holdout_day"], "rounds": len(wave["rounds"]),
                      "status": status, "rows": rows})
    return {"sites": sites, "waves": waves, "forward": forward}
