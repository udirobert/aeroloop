import hashlib
import json
from datetime import datetime, timezone

import pytest

from aeroloop_subnet import regime_analysis as ra


def identity_params():
    return {"scale": 1.0, "humidity_coef": 0.0, "wind_coef": 0.0, "precip_coef": 0.0, "bias": 0.0}


def holdout_row(index, actual, humidity, timestamp):
    return {
        "station_id": "sc:1",
        "timestamp": timestamp,
        "inputs": {
            "pm10_subject": actual,
            "humidity": humidity,
            "wind_speed": 5.0,
            "precipitation": 0.0,
            "timestamp": timestamp,
        },
        "actual": actual,
    }


def score_doc(rows):
    return {
        "kind": "aeroloop-subnet-round-evidence",
        "synthetic": False,
        "incentive_version": "test-incentive",
        "challenge": {
            "challenge_id": "regime-test",
            "species": "PM10",
            "tune_cutoff": "2026-01-01T23:00:00+00:00",
            "incumbent_version": "identity-raw-sensor-v0",
            "incumbent_params": identity_params(),
            "holdout_window": {"start": rows[0]["timestamp"], "end": rows[-1]["timestamp"]},
        },
        "forward_round": {"round_id": "regime-test"},
        "holdout_reveal": rows,
        "miners": [
            {
                "miner_id": "miner-a",
                "status": "scored",
                "model": "test-plus-one",
                "mae": 1.0,
                "params": {**identity_params(), "bias": 1.0},
            },
            {"miner_id": "miner-b", "status": "transport_error", "params": None},
        ],
    }


def write_round(root, name="round1"):
    rows = [
        holdout_row(0, 10.0, 50.0, "2026-01-02T00:00:00+00:00"),
        holdout_row(1, 60.0, 70.0, "2026-01-02T01:00:00+00:00"),
        holdout_row(2, 200.0, 90.0, "2026-01-02T02:00:00+00:00"),
        holdout_row(3, 20.0, None, "2026-01-03T03:00:00+00:00"),
    ]
    round_dir = root / name
    round_dir.mkdir(parents=True)
    path = round_dir / "score.json"
    path.write_text(json.dumps(score_doc(rows)) + "\n")
    tune_rows = []
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(12):
        ts = base.replace(hour=index).isoformat()
        value = 20.0 + index
        tune_rows.append({
            "station_id": "sc:1",
            "timestamp": ts,
            "inputs": {
                "pm10_subject": value,
                "humidity": 50.0,
                "wind_speed": 5.0,
                "precipitation": 0.0,
                "timestamp": ts,
            },
            "actual": value + 1.0,
        })
    challenge = dict(score_doc(rows)["challenge"])
    challenge["tune"] = tune_rows
    (round_dir / "round.json").write_text(json.dumps({"challenge": challenge}) + "\n")
    return round_dir, path


def test_regime_analysis_bins_thresholds_and_preserves_source(tmp_path):
    round_dir, score_path = write_round(tmp_path)
    before = hashlib.sha256(score_path.read_bytes()).hexdigest()

    result = ra.analyze_round_file(round_dir)

    assert score_path.read_bytes() and hashlib.sha256(score_path.read_bytes()).hexdigest() == before
    incumbent = result["subjects"]["incumbent"]
    assert incumbent["overall"] == {"n": 4, "mae": 0.0, "rmse": 0.0, "bias": 0.0}
    assert incumbent["humidity_bins"]["lt60"]["n"] == 1
    assert incumbent["humidity_bins"]["60_to_80"]["n"] == 1
    assert incumbent["humidity_bins"]["gt80"]["n"] == 1
    assert incumbent["humidity_bins"]["missing"]["n"] == 1
    bins = incumbent["reference_concentration_bins"]["bins"]
    assert bins["lt50"]["n"] == 2
    assert bins["50_to_190"]["n"] == 1
    assert bins["gte190"]["n"] == 1
    assert incumbent["days_since_tune_cutoff"]["0"]["n"] == 3
    assert incumbent["days_since_tune_cutoff"]["1"]["n"] == 1
    threshold = incumbent["threshold"]
    assert threshold["status"] == "evaluated"
    assert threshold["reference_events"] == 1
    assert (threshold["tp"], threshold["fp"], threshold["fn"], threshold["tn"]) == (1, 0, 0, 3)
    miner = result["subjects"]["miner-a"]
    assert miner["overall"]["mae"] == 1.0
    assert result["skipped_miners"] == [
        {
            "miner_id": "miner-b",
            "status": "transport_error",
            "reason": "not scored or no committed parametric correction",
        }
    ]
    efficiency = result["calibration_efficiency"]
    assert efficiency["status"] == "completed"
    assert efficiency["tune_source_file"] == "round.json"
    assert efficiency["valid_tune_rows"] == 12
    first = efficiency["strategies"]["heuristic_ols"][0]
    assert first["fraction"] == 0.2
    assert first["tune_rows"] == 3
    assert first["status"] == "completed"
    assert first["holdout"]["n"] == 4


def test_threshold_not_evaluated_without_reference_events(tmp_path):
    round_dir, _ = write_round(tmp_path)
    doc = json.loads((round_dir / "score.json").read_text())
    for row in doc["holdout_reveal"]:
        row["actual"] = 20.0
        row["inputs"]["pm10_subject"] = 20.0

    result = ra.analyze_score_document(doc)

    assert result["subjects"]["incumbent"]["threshold"]["status"] == "not_evaluated_no_reference_events"
    assert result["subjects"]["incumbent"]["threshold"]["reference_events"] == 0


def test_negative_subject_and_reference_pairs_are_excluded(tmp_path):
    rows = [
        holdout_row(0, 10.0, 50.0, "2026-01-02T00:00:00+00:00"),
        holdout_row(1, -2.0, 50.0, "2026-01-02T01:00:00+00:00"),
        holdout_row(2, 30.0, 50.0, "2026-01-02T02:00:00+00:00"),
    ]
    rows[1]["inputs"]["pm10_subject"] = 4.0
    rows[2]["inputs"]["pm10_subject"] = -1.0
    doc = score_doc(rows)

    result = ra.analyze_score_document(doc)
    excluded = result["subjects"]["incumbent"]["excluded"]

    assert result["subjects"]["incumbent"]["overall"]["n"] == 1
    assert excluded["negative_reference"] == 1
    assert excluded["negative_subject"] == 1


def test_analyze_paths_discovers_wave_rounds_and_write_report_refuses_overwrite(tmp_path):
    wave = tmp_path / "wave"
    write_round(wave, "round-a")
    write_round(wave, "round-b")

    report = ra.analyze_paths([wave])
    out = tmp_path / "report.json"
    written = ra.write_report(report, out)

    assert written == out
    assert report["kind"] == ra.ANALYSIS_KIND
    assert report["round_count"] == 2
    assert json.loads(out.read_text())["round_count"] == 2
    with pytest.raises(ValueError, match="refusing to overwrite"):
        ra.write_report(report, out)
