import json
from pathlib import Path

import pytest

from aeroloop_subnet.incentive_lab import comparison, shadow_shares


def test_published_lab_replays_without_live_inputs(monkeypatch):
    monkeypatch.delenv("TOURNAMENT_WINDOWS", raising=False)
    report = comparison()
    path = Path(__file__).resolve().parents[2] / "submission/evidence/incentive-comparison-v1.json"
    assert report == json.loads(path.read_bytes())
    assert report["synthetic"] and not report["active"]
    cases = report["cases"]
    harmful = cases["late_reversal"]
    assert harmful["miners"][0]["mae"] > harmful["incumbent_mae"]
    assert harmful["v03"]["a"] > 0 and harmful["shadow"]["a"] == 0
    assert cases["slow_a"]["shadow"] == cases["control"]["shadow"] == cases["same_operator_variants"]["shadow"]
    assert cases["a_misses_round"]["shadow"] == {"a": 0, "b": 1}
    assert cases["no_gain"]["shadow"] == {"a": 0, "b": 0}
    for name in ("faster_identical", "identical_outputs_dry_weather"):
        shares = cases[name]["shadow"]
        assert shares["a"] == shares["c"]
        assert shares["a"] + shares["c"] == pytest.approx(cases["control"]["shadow"]["a"])
    assert cases["near_duplicate_bridge"]["v03"]["c"] == 1
    assert cases["near_duplicate_bridge"]["shadow"]["b"] > 0


def test_shadow_refuses_live_data_and_ambiguous_ownership():
    row = {"miner_id": "a", "status": "invalid"}
    data = {"incentive_version": "aeroloop-incentive/0.3", "synthetic": True, "miners": [row]}
    with pytest.raises(ValueError, match="synthetic"):
        shadow_shares({**data, "synthetic": False}, {"a": "owner"})
    for bad in ({}, {"a": ""}, {"a": "owner", "b": "other"}):
        with pytest.raises(ValueError, match="operator roster"):
            shadow_shares(data, bad)
    with pytest.raises(ValueError, match="unique miner"):
        shadow_shares({**data, "miners": [row, row]}, {"a": "owner"})
    assert shadow_shares(data, {"a": "owner"}) == {"owner": 0.0}
