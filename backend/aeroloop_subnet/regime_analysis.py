"""Offline regime-robustness diagnostics for scored forward rounds.

This module reads committed, already-scored round evidence and produces a
post-hoc diagnostic appendix. It never changes miner weights, round inputs,
or the frozen evidence it reads. Its purpose is to make humidity,
concentration-regime, drift-with-time, and threshold-event behavior visible
before future incentive mechanisms are designed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

import prediction

ANALYSIS_KIND = "aeroloop-subnet-regime-analysis-v1"
HUMIDITY_BINS = ("lt60", "60_to_80", "gt80", "missing")
CONCENTRATION_BIN_EDGES = {
    "PM25": (10.0, 25.0),
    "PM10": (50.0, 190.0),
}

INTEGRITY_NOTES = [
    "post-scoring diagnostic only; no miner credit, weight, commitment, or frozen input is changed",
    "negative subject or reference concentrations are excluded as physically invalid, "
    "matching the trust-engine quality filter",
    "humidity and concentration bins are diagnostic bands, not regulatory or certification classes",
    "threshold counts use operator-selected analysis triggers; they are not compliance determinations",
    "small bins are descriptive only and must not be read as statistically powered evidence",
    "rounds using neutral-placeholder or missing weather cannot support weather-regime conclusions",
]


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def round3(value: Optional[float]) -> Optional[float]:
    return round(value, 3) if value is not None else None


def basic_metrics(rows: List[Mapping[str, Any]]) -> Dict[str, Any]:
    n = len(rows)
    if not n:
        return {"n": 0, "mae": None, "rmse": None, "bias": None}
    errors = [float(row["predicted"]) - float(row["actual"]) for row in rows]
    mae = sum(abs(error) for error in errors) / n
    rmse = (sum(error * error for error in errors) / n) ** 0.5
    bias = sum(errors) / n
    return {"n": n, "mae": round3(mae), "rmse": round3(rmse), "bias": round3(bias)}


def humidity_bin(value: Any) -> str:
    if not finite(value):
        return "missing"
    value = float(value)
    if value < 60.0:
        return "lt60"
    if value <= 80.0:
        return "60_to_80"
    return "gt80"


def concentration_bin_labels(edges: Tuple[float, float]) -> Tuple[str, str, str]:
    low, high = edges

    def fmt(value: float) -> str:
        return str(int(value)) if value.is_integer() else str(value)

    return (f"lt{fmt(low)}", f"{fmt(low)}_to_{fmt(high)}", f"gte{fmt(high)}")


def concentration_bin(species: str, value: Any) -> str:
    edges = CONCENTRATION_BIN_EDGES[species]
    labels = concentration_bin_labels(edges)
    if not finite(value):
        return "missing"
    value = float(value)
    if value < edges[0]:
        return labels[0]
    if value < edges[1]:
        return labels[1]
    return labels[2]


def grouped_metrics(rows: List[Mapping[str, Any]], key: str, labels: Iterable[str]) -> Dict[str, Any]:
    out = {}
    for label in labels:
        out[label] = basic_metrics([row for row in rows if row.get(key) == label])
    return out


def rate(numerator: int, denominator: int) -> Optional[float]:
    return round3(numerator / denominator) if denominator else None


def threshold_analysis(rows: List[Mapping[str, Any]], threshold: Optional[float]) -> Dict[str, Any]:
    if threshold is None:
        return {
            "status": "not_configured",
            "threshold": None,
            "note": "no operator-selected analysis trigger configured for this species",
        }
    tp = fp = fn = tn = 0
    for row in rows:
        actual_event = float(row["actual"]) >= threshold
        predicted_event = float(row["predicted"]) >= threshold
        if actual_event and predicted_event:
            tp += 1
        elif not actual_event and predicted_event:
            fp += 1
        elif actual_event and not predicted_event:
            fn += 1
        else:
            tn += 1
    reference_events = tp + fn
    status = "evaluated" if reference_events else "not_evaluated_no_reference_events"
    return {
        "status": status,
        "threshold": threshold,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "reference_events": reference_events,
        "event_recall": rate(tp, tp + fn),
        "event_precision": rate(tp, tp + fp),
        "false_positive_rate": rate(fp, fp + tn),
        "note": "operator-selected analysis trigger; not a compliance determination",
    }


def measurement_value(inputs: Mapping[str, Any], species: str) -> Optional[float]:
    value = inputs.get("pm25_subject" if species == "PM25" else "pm10_subject")
    return float(value) if finite(value) else None


def prepare_rows(
    params: Mapping[str, Any],
    holdout: List[Mapping[str, Any]],
    species: str,
    tune_cutoff: datetime,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    rows: List[Dict[str, Any]] = []
    excluded = {
        "missing_actual": 0,
        "missing_subject": 0,
        "negative_subject": 0,
        "negative_reference": 0,
    }
    for item in holdout:
        inputs = item.get("inputs") or {}
        actual = item.get("actual")
        subject = measurement_value(inputs, species)
        if not finite(actual):
            excluded["missing_actual"] += 1
            continue
        if subject is None:
            excluded["missing_subject"] += 1
            continue
        if subject < 0:
            excluded["negative_subject"] += 1
            continue
        if float(actual) < 0:
            excluded["negative_reference"] += 1
            continue
        timestamp = parse_time(item["timestamp"])
        predicted = prediction.predict("v2-improved", inputs, dict(params))
        humidity = humidity_bin(inputs.get("humidity"))
        concentration = concentration_bin(species, actual)
        rows.append({
            "timestamp": item["timestamp"],
            "actual": float(actual),
            "subject": subject,
            "predicted": float(predicted),
            "humidity_bin": humidity,
            "reference_bin": concentration,
            "days_since_tune_cutoff": str((timestamp - tune_cutoff).days),
        })
    return rows, excluded


def weather_mode(holdout: List[Mapping[str, Any]]) -> str:
    sources = set()
    neutral = 0
    for row in holdout:
        inputs = row.get("inputs") or {}
        if inputs.get("weather_source"):
            sources.add(str(inputs["weather_source"]))
        note = str(inputs.get("weather_fields_note", ""))
        if note.startswith("neutral placeholders"):
            neutral += 1
    if sources:
        return "+".join(sorted(sources))
    if neutral == len(holdout) and holdout:
        return "neutral-placeholder"
    return "missing-or-mixed"


def subject_diagnostics(
    params: Mapping[str, Any],
    holdout: List[Mapping[str, Any]],
    *,
    species: str,
    tune_cutoff: datetime,
    threshold: Optional[float],
) -> Dict[str, Any]:
    rows, excluded = prepare_rows(params, holdout, species, tune_cutoff)
    edges = CONCENTRATION_BIN_EDGES[species]
    concentration_labels = concentration_bin_labels(edges) + ("missing",)
    day_labels = sorted({row["days_since_tune_cutoff"] for row in rows}, key=int)
    return {
        "overall": basic_metrics(rows),
        "excluded": excluded,
        "humidity_bins": grouped_metrics(rows, "humidity_bin", HUMIDITY_BINS),
        "reference_concentration_bins": {
            "edges_ug_m3": list(edges),
            "bins": grouped_metrics(rows, "reference_bin", concentration_labels),
        },
        "days_since_tune_cutoff": grouped_metrics(rows, "days_since_tune_cutoff", day_labels),
        "threshold": threshold_analysis(rows, threshold),
    }


def valid_tune_rows(rows: List[Mapping[str, Any]], species: str) -> List[Dict[str, Any]]:
    """Chronological tune rows passing the same physical-value filter as diagnostics."""
    valid = []
    for row in sorted(rows, key=lambda item: item.get("timestamp", "")):
        inputs = row.get("inputs") or {}
        actual = row.get("actual")
        subject = measurement_value(inputs, species)
        if not finite(actual) or subject is None:
            continue
        if subject < 0 or float(actual) < 0:
            continue
        copied = dict(row)
        copied["inputs"] = dict(inputs)
        copied["actual"] = float(actual)
        valid.append(copied)
    return valid


def span_hours(rows: List[Mapping[str, Any]]) -> Optional[float]:
    if len(rows) < 2:
        return 0.0 if rows else None
    start = parse_time(rows[0]["timestamp"])
    end = parse_time(rows[-1]["timestamp"])
    return round3((end - start).total_seconds() / 3600.0)


def calibration_efficiency_analysis(
    tune_rows: List[Mapping[str, Any]],
    holdout: List[Mapping[str, Any]],
    *,
    species: str,
    incumbent_params: Mapping[str, Any],
    tune_cutoff: datetime,
    fractions: Tuple[float, ...] = (0.2, 0.5, 0.8, 1.0),
) -> Dict[str, Any]:
    """Fixed, diagnostic tune-fraction ablation using repository-controlled strategies.

    This is not a reconstruction of what independent miners would have done with
    less data: committed miner responses do not include their training procedure.
    It is a controlled reference benchmark using AeroLoop's deterministic miner
    strategies, with predeclared fractions and no adoption or weight consequence.
    """
    import agent

    valid = valid_tune_rows(tune_rows, species)
    result: Dict[str, Any] = {
        "status": "completed" if valid else "insufficient_valid_tune_rows",
        "basis": (
            "earliest chronological tune rows only; fixed fractions; post-scoring diagnostic, "
            "never used for adoption or weight setting"
        ),
        "fractions": list(fractions),
        "valid_tune_rows": len(valid),
        "input_tune_rows": len(tune_rows),
        "strategies": {},
        "integrity_notes": [
            "independent miner data efficiency cannot be inferred from final committed params alone",
            "negative or missing subject/reference values are excluded before fitting",
            "holdout results compare predeclared baselines; they must not be used to retroactively select a winner",
        ],
    }
    if not valid:
        return result

    fitters = {
        "heuristic_ols": agent.heuristic_params,
        "robust_huber": agent.robust_heuristic_params,
        "adaptive_robust_weather": agent.adaptive_robust_weather_params,
    }
    for name, fitter in fitters.items():
        rows_out = []
        for fraction in fractions:
            count = max(2, int(math.ceil(len(valid) * fraction)))
            count = min(len(valid), count)
            subset = valid[:count]
            row: Dict[str, Any] = {
                "fraction": fraction,
                "tune_rows": count,
                "tune_elapsed_hours": span_hours(subset),
                "tune_end": subset[-1]["timestamp"] if subset else None,
            }
            try:
                tune_errors = agent._errors_for(dict(incumbent_params), subset)
                params = fitter(dict(incumbent_params), tune_errors)
                prepared, excluded = prepare_rows(params, holdout, species, tune_cutoff)
                row.update({
                    "status": "completed",
                    "params": params,
                    "holdout": basic_metrics(prepared),
                    "excluded": excluded,
                })
            except Exception as exc:  # diagnostic benchmark must not discard the round appendix
                row.update({"status": "error", "error_type": type(exc).__name__, "error": str(exc)})
            rows_out.append(row)
        result["strategies"][name] = rows_out
    return result


def load_full_challenge_tune(round_dir: str | Path) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    """Load full challenge tune rows from round.json or pretruth.json when present."""
    root = Path(round_dir)
    for name in ("round.json", "pretruth.json"):
        path = root / name
        if not path.exists():
            continue
        try:
            doc = json.loads(path.read_text())
        except json.JSONDecodeError:
            return None, f"{name} is not valid JSON"
        tune = ((doc.get("challenge") or {}).get("tune"))
        if isinstance(tune, list) and tune:
            return list(tune), name
    return None, None


def threshold_for_species(
    species: str,
    pm25_threshold: Optional[float],
    pm10_threshold: Optional[float],
) -> Optional[float]:
    return pm10_threshold if species == "PM10" else pm25_threshold


def analyze_score_document(
    doc: Mapping[str, Any],
    *,
    source_path: Optional[Path] = None,
    pm25_threshold: Optional[float] = None,
    pm10_threshold: Optional[float] = 190.0,
) -> Dict[str, Any]:
    if doc.get("kind") != "aeroloop-subnet-round-evidence":
        raise ValueError("expected aeroloop-subnet-round-evidence score.json")
    challenge = doc.get("challenge") or {}
    species = challenge.get("species") or doc.get("species")
    if species not in CONCENTRATION_BIN_EDGES:
        raise ValueError(f"unsupported or missing species {species!r}")
    holdout = list(doc.get("holdout_reveal") or [])
    if not holdout:
        raise ValueError("score evidence has no holdout_reveal rows")
    tune_cutoff = parse_time(challenge["tune_cutoff"])
    threshold = threshold_for_species(species, pm25_threshold, pm10_threshold)

    subjects: Dict[str, Any] = {}
    incumbent_params = challenge.get("incumbent_params")
    if incumbent_params:
        subjects["incumbent"] = {
            "model": challenge.get("incumbent_version"),
            "role": "committed_incumbent",
            **subject_diagnostics(
                incumbent_params,
                holdout,
                species=species,
                tune_cutoff=tune_cutoff,
                threshold=threshold,
            ),
        }

    skipped_miners = []
    for miner in doc.get("miners") or []:
        miner_id = miner.get("miner_id")
        if miner.get("status") != "scored" or not isinstance(miner.get("params"), dict):
            skipped_miners.append({
                "miner_id": miner_id,
                "status": miner.get("status"),
                "reason": "not scored or no committed parametric correction",
            })
            continue
        subjects[str(miner_id)] = {
            "model": miner.get("model"),
            "role": "miner",
            "score_mae": miner.get("mae"),
            **subject_diagnostics(
                miner["params"],
                holdout,
                species=species,
                tune_cutoff=tune_cutoff,
                threshold=threshold,
            ),
        }

    result: Dict[str, Any] = {
        "round_id": (doc.get("forward_round") or {}).get("round_id") or challenge.get("challenge_id"),
        "species": species,
        "synthetic": doc.get("synthetic"),
        "incentive_version": doc.get("incentive_version"),
        "holdout_rows": len(holdout),
        "holdout_window": challenge.get("holdout_window"),
        "tune_cutoff": challenge.get("tune_cutoff"),
        "weather_mode": weather_mode(holdout),
        "analysis_threshold": threshold,
        "subjects": subjects,
        "skipped_miners": skipped_miners,
    }
    if source_path is not None:
        result["source_score_sha256"] = sha256_file(source_path)
    return result


def analyze_round_file(
    round_dir: str | Path,
    *,
    pm25_threshold: Optional[float] = None,
    pm10_threshold: Optional[float] = 190.0,
    include_calibration_efficiency: bool = True,
) -> Dict[str, Any]:
    path = Path(round_dir) / "score.json"
    if not path.exists():
        raise ValueError(f"missing score.json in {round_dir}")
    doc = json.loads(path.read_text())
    result = analyze_score_document(
        doc,
        source_path=path,
        pm25_threshold=pm25_threshold,
        pm10_threshold=pm10_threshold,
    )
    if include_calibration_efficiency:
        tune_rows, tune_source = load_full_challenge_tune(round_dir)
        if tune_rows is None:
            result["calibration_efficiency"] = {
                "status": "unavailable_missing_full_challenge_tune",
                "note": (
                    "score.json contains only a challenge summary; round.json or pretruth.json "
                    "is needed for ablation"
                ),
            }
        else:
            result["calibration_efficiency"] = calibration_efficiency_analysis(
                tune_rows,
                list(doc.get("holdout_reveal") or []),
                species=result["species"],
                incumbent_params=(doc.get("challenge") or {}).get("incumbent_params") or {},
                tune_cutoff=parse_time((doc.get("challenge") or {})["tune_cutoff"]),
            )
            result["calibration_efficiency"]["tune_source_file"] = tune_source
    return result


def discover_round_dirs(path: str | Path) -> List[Path]:
    root = Path(path)
    if (root / "score.json").exists():
        return [root]
    if not root.is_dir():
        raise ValueError(f"not a round or wave directory: {root}")
    rounds = sorted(child for child in root.iterdir() if child.is_dir() and (child / "score.json").exists())
    if not rounds:
        raise ValueError(f"no scored round directories under {root}")
    return rounds


def analyze_paths(
    paths: List[str | Path],
    *,
    pm25_threshold: Optional[float] = None,
    pm10_threshold: Optional[float] = 190.0,
    include_calibration_efficiency: bool = True,
) -> Dict[str, Any]:
    round_dirs: List[Path] = []
    for path in paths:
        round_dirs.extend(discover_round_dirs(path))
    unique_dirs = sorted(set(round_dirs))
    rounds = [
        analyze_round_file(
            round_dir,
            pm25_threshold=pm25_threshold,
            pm10_threshold=pm10_threshold,
            include_calibration_efficiency=include_calibration_efficiency,
        )
        for round_dir in unique_dirs
    ]
    return {
        "kind": ANALYSIS_KIND,
        "generated_at": utcnow_iso(),
        "round_count": len(rounds),
        "inputs": [str(path) for path in unique_dirs],
        "thresholds": {
            "PM25": pm25_threshold,
            "PM10": pm10_threshold,
            "basis": "operator-selected analysis triggers; not compliance determinations",
        },
        "concentration_bin_edges_ug_m3": {
            species: list(edges) for species, edges in CONCENTRATION_BIN_EDGES.items()
        },
        "integrity_notes": INTEGRITY_NOTES,
        "rounds": rounds,
    }


def write_report(report: Mapping[str, Any], out: str | Path, *, replace: bool = False) -> Path:
    path = Path(out)
    if path.exists() and not replace:
        raise ValueError(f"refusing to overwrite existing report: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Offline regime diagnostics for scored AeroLoop forward rounds",
    )
    parser.add_argument(
        "--path",
        action="append",
        required=True,
        help="scored round directory or wave directory containing scored rounds; repeatable",
    )
    parser.add_argument("--out", required=True, help="write diagnostic JSON here")
    parser.add_argument("--replace", action="store_true", help="overwrite an existing output report")
    parser.add_argument("--pm25-threshold", type=float, default=None)
    parser.add_argument("--pm10-threshold", type=float, default=190.0)
    parser.add_argument(
        "--no-calibration-efficiency",
        action="store_true",
        help="skip the controlled tune-fraction diagnostic ablation",
    )
    args = parser.parse_args()

    report = analyze_paths(
        args.path,
        pm25_threshold=args.pm25_threshold,
        pm10_threshold=args.pm10_threshold,
        include_calibration_efficiency=not args.no_calibration_efficiency,
    )
    out = write_report(report, args.out, replace=args.replace)
    print(json.dumps({
        "status": "written",
        "out": str(out),
        "round_count": report["round_count"],
        "kind": report["kind"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
