import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

import pytest

from aeroloop_subnet import forward_round
from aeroloop_subnet.forward_proof import parse_time
from aeroloop_subnet.pilot_results import _errors, historical_site, reviewed_results
from aeroloop_subnet.scheduled_wave import PLAN, attempt_wave, load_plan


def test_offset_fit_never_sees_evaluation_hours():
    path = Path(load_plan(PLAN)[1]["source"]) / "pm10-sc89661" / "pretruth.json"
    fixture = json.loads(path.read_bytes())
    for i, row in enumerate(fixture["challenge"]["tune"]):
        row["inputs"]["pm10_subject"] = 30
        # Leaking the later 45 hours into the median would flip its sign.
        row["actual"] = 50 if 36 <= i < 96 else 20
    result = historical_site(fixture)
    assert result["bias"] == 10
    assert result["training_hours"] == 96
    assert len(result["hours"]) == 45
    assert result["raw"]["mae"] == 10
    assert result["corrected"]["mae"] == 20
    fixture["challenge"]["tune"][-1]["timestamp"] = "2026-12-25T00:00:00Z"
    with pytest.raises(ValueError, match="inconsistent hourly"):
        historical_site(fixture)


def test_action_threshold_is_inclusive():
    assert _errors([189, 190, 190], [190, 189, 190]) == {
        "mae": pytest.approx(2 / 3), "missed": 1, "false_alarms": 1,
    }


def test_review_requires_complete_replay_and_matching_proposal(tmp_path, monkeypatch):
    wave = load_plan(PLAN)[1]
    name = "pm10-sc58553"
    wave["rounds"] = {name: wave["rounds"][name]}
    start = parse_time(wave["holdout_day"] + "T00:00:00Z")
    closed = start + timedelta(days=1)

    async def fake_hours(state):
        # Test-only stand-ins; no archive requests and no changes to source files.
        rows = deepcopy(state["challenge"]["tune"][:18])
        for i, row in enumerate(rows):
            row["timestamp"] = row["inputs"]["timestamp"] = (start + timedelta(hours=i)).isoformat()
            row["inputs"]["pm10_subject"] = 7.0
            row["actual"] = 12.0
        return rows

    monkeypatch.setattr(forward_round, "_fetch_holdout_for_state", fake_hours)
    monkeypatch.setattr(forward_round, "utcnow", lambda: closed)
    _, scores, proposal = attempt_wave(wave, {}, closed)
    assert proposal is not None
    (tmp_path / name).mkdir()
    score_path = tmp_path / name / "score.json"
    score_path.write_text(json.dumps(scores[name]))
    aggregate_path = tmp_path / "aggregate.json"
    aggregate_path.write_text(json.dumps(proposal))
    with pytest.raises(ValueError, match="holdout not closed"):
        reviewed_results(wave, tmp_path, closed - timedelta(seconds=1))
    verified, sites = reviewed_results(wave, tmp_path, closed)
    assert verified["weights"] == proposal["weights"]
    assert sites[0]["hours"] == 18 and sites[0]["raw"]["mae"] == 5
    assert set(sites[0]["miners"]) == set(proposal["weights"])
    proposal["weights"]["miner-a"] = 2
    aggregate_path.write_text(json.dumps(proposal))
    with pytest.raises(ValueError, match="aggregate differs"):
        reviewed_results(wave, tmp_path, closed)
    scores[name]["miners"][0]["mae"] = 99
    score_path.write_text(json.dumps(scores[name]))
    with pytest.raises(ValueError, match="score replay differs"):
        reviewed_results(wave, tmp_path, closed)
    scores[name]["holdout_reveal"][0]["actual"] = float("nan")
    score_path.write_text(json.dumps(scores[name]))
    with pytest.raises(ValueError, match="inconsistent hourly"):
        reviewed_results(wave, tmp_path, closed)
