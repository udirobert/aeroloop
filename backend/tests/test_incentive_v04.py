"""v0.4 overall-accuracy guard: quality credit is capped at whole-period gain.

The late_reversal fixture reproduces the stress-test pathology: a correction
that improves two of three windows yet worsens overall error. v0.3 pays it;
v0.4 must pay nothing. Frozen waves stay on v0.3, so the default is unchanged.
"""

import pytest

from aeroloop_subnet.fixtures import build_challenge, deterministic_pairs
from aeroloop_subnet.protocol import CorrectionResponse, with_commitment
from aeroloop_subnet.real_fixture import IDENTITY_INCUMBENT_PARAMS
from aeroloop_subnet.validator import INCENTIVE_V03, INCENTIVE_V04, evaluate_round


def _fixture():
    challenge, holdout = build_challenge(deterministic_pairs(36))
    challenge = challenge.model_copy(update={
        "incumbent_params": dict(IDENTITY_INCUMBENT_PARAMS), "incumbent_version": "identity-synthetic",
    })

    def offset(bias):
        return with_commitment(CorrectionResponse(
            challenge_id=challenge.challenge_id,
            params={**IDENTITY_INCUMBENT_PARAMS, "bias": bias},
        ))

    reversal = [*holdout[:8], *[{**r, "actual": r["inputs"]["pm25_model"] - 1.5} for r in holdout[8:]]]
    return challenge, holdout, reversal, offset


def test_v04_zeroes_overall_harmful_correction_that_v03_pays():
    challenge, holdout, reversal, offset = _fixture()
    entries = [("a", offset(2.5), 200), ("b", offset(0.75), 300)]

    v03 = evaluate_round(challenge, entries, reversal, incentive_version=INCENTIVE_V03)
    v04 = evaluate_round(challenge, entries, reversal, incentive_version=INCENTIVE_V04)

    a_v03 = next(row for row in v03["miners"] if row["miner_id"] == "a")
    a_v04 = next(row for row in v04["miners"] if row["miner_id"] == "a")
    assert a_v03["mae"] > v03["incumbent"]["mae"], "fixture must be overall-harmful"
    assert a_v03["raw_credit"] > 0, "v0.3 is expected to pay the pathology"
    assert a_v04["raw_credit"] == 0.0
    assert v04["weights"]["a"] == 0.0
    assert v04["weights"]["b"] == 1.0
    assert v04["incentive_version"] == INCENTIVE_V04
    assert v03["incentive_version"] == INCENTIVE_V03


def test_v04_keeps_genuine_improvement_positive_and_capped():
    challenge, holdout, _, offset = _fixture()
    entries = [("a", offset(1.5), 200), ("b", offset(0.75), 300)]

    v03 = evaluate_round(challenge, entries, holdout, incentive_version=INCENTIVE_V03)
    v04 = evaluate_round(challenge, entries, holdout, incentive_version=INCENTIVE_V04)

    for evidence in (v03, v04):
        assert evidence["weights"]["a"] > evidence["weights"]["b"] > 0
    for row in v04["miners"]:
        assert 0 < row["quality_credit"] <= row["overall_improvement"] + 1e-9
        assert row["quality_credit"] <= next(
            r["quality_credit"] for r in v03["miners"] if r["miner_id"] == row["miner_id"]
        ) + 1e-9


def test_unknown_incentive_version_is_rejected():
    challenge, holdout, _, offset = _fixture()
    with pytest.raises(ValueError, match="unknown incentive version"):
        evaluate_round(challenge, [("a", offset(1.0), 100)], holdout, incentive_version="aeroloop-incentive/9.9")


def test_default_remains_v03_for_frozen_replays():
    challenge, holdout, reversal, offset = _fixture()
    entries = [("a", offset(2.5), 200), ("b", offset(0.75), 300)]
    evidence = evaluate_round(challenge, entries, reversal)
    assert evidence["incentive_version"] == INCENTIVE_V03
    assert evidence["weights"]["a"] > 0, "default must reproduce v0.3 exactly"
