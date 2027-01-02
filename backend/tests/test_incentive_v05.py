"""v0.5 duplicate-market rules: non-transitive groups share one credit budget."""

import pytest

from aeroloop_subnet.fixtures import build_challenge, deterministic_pairs
from aeroloop_subnet.protocol import CorrectionResponse, with_commitment
from aeroloop_subnet.real_fixture import IDENTITY_INCUMBENT_PARAMS
from aeroloop_subnet.validator import INCENTIVE_V04, INCENTIVE_V05, evaluate_round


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

    return challenge, holdout, offset


def _rows(evidence):
    return {row["miner_id"]: row for row in evidence["miners"]}


def test_v05_exact_duplicate_group_shares_one_fixed_quality_budget():
    challenge, holdout, offset = _fixture()
    base = offset(1.5)

    def run(copies):
        entries = [(f"copy-{index}", base, 200 + index) for index in range(copies)]
        return evaluate_round(challenge, entries, holdout, incentive_version=INCENTIVE_V05)

    one = run(1)
    three = run(3)
    five = run(5)

    def positive_group_total(evidence):
        return sum(row["credit_before_latency"] for row in evidence["miners"])

    single_credit = positive_group_total(one)
    assert single_credit > 0
    assert positive_group_total(three) == pytest.approx(single_credit)
    assert positive_group_total(five) == pytest.approx(single_credit)

    rows = _rows(three)
    assert {row["duplicate_group_size"] for row in rows.values()} == {3}
    assert sum(row["duplicate_credit_share"] for row in rows.values()) == pytest.approx(1.0)
    assert all(row["credit_before_latency"] > 0 for row in rows.values())
    assert all(row["duplicate_penalty"] is False for row in rows.values())


def test_v05_group_budget_is_allocated_proportionally_to_member_quality():
    challenge, holdout, offset = _fixture()
    better = offset(1.5)
    weaker = with_commitment(better.model_copy(update={
        "params": {**better.params, "bias": better.params["bias"] + 0.2},
        "commitment_sha256": "",
    }))

    evidence = evaluate_round(
        challenge,
        [("better", better, 200), ("weaker", weaker, 200)],
        holdout,
        incentive_version=INCENTIVE_V05,
    )
    rows = _rows(evidence)

    assert rows["better"]["duplicate_of"] is None
    assert rows["weaker"]["duplicate_of"] == "better"
    assert rows["better"]["quality_credit"] > rows["weaker"]["quality_credit"] > 0
    group_budget = rows["better"]["duplicate_group_budget"]
    total = rows["better"]["credit_before_latency"] + rows["weaker"]["credit_before_latency"]
    assert total == pytest.approx(group_budget)
    assert rows["better"]["credit_before_latency"] > rows["weaker"]["credit_before_latency"]


def test_v05_groups_behavioral_duplicates_even_when_parameters_escape_the_threshold():
    challenge, holdout, offset = _fixture()
    base = offset(1.5)
    escaped = with_commitment(base.model_copy(update={
        # Far outside the normalized parameter threshold, but precipitation is
        # zero throughout this fixture so the correction behaviour is identical.
        "params": {**base.params, "precip_coef": 4.0},
        "commitment_sha256": "",
    }))

    v04 = evaluate_round(
        challenge,
        [("base", base, 200), ("escaped-copy", escaped, 210)],
        holdout,
        incentive_version=INCENTIVE_V04,
    )
    v05 = evaluate_round(
        challenge,
        [("base", base, 200), ("escaped-copy", escaped, 210)],
        holdout,
        incentive_version=INCENTIVE_V05,
    )

    assert _rows(v04)["escaped-copy"]["duplicate_of"] is None
    rows = _rows(v05)
    assert rows["escaped-copy"]["duplicate_of"] == "base"
    assert rows["escaped-copy"]["duplicate_output_rms"] == 0.0
    total = rows["base"]["credit_before_latency"] + rows["escaped-copy"]["credit_before_latency"]
    assert total == pytest.approx(rows["base"]["duplicate_group_budget"])


def test_v05_grouping_is_not_transitive_across_a_bridge():
    challenge, holdout, offset = _fixture()
    # In normalized RMS space a bias step of 0.2 is inside the 0.005 threshold,
    # while the two endpoints 0.4 apart are outside it. v0.3/v0.4 union-find
    # chained all three; v0.5 compares only with each group's first member.
    a = offset(1.0)
    bridge = offset(1.2)
    c = offset(1.4)

    v04 = evaluate_round(
        challenge,
        [("a", a, 100), ("bridge", bridge, 200), ("c", c, 300)],
        holdout,
        incentive_version=INCENTIVE_V04,
    )
    v05 = evaluate_round(
        challenge,
        [("a", a, 100), ("bridge", bridge, 200), ("c", c, 300)],
        holdout,
        incentive_version=INCENTIVE_V05,
    )

    assert _rows(v04)["c"]["duplicate_penalty"] is True
    rows = _rows(v05)
    assert rows["bridge"]["duplicate_of"] == "a"
    assert rows["c"]["duplicate_of"] is None
    assert rows["c"]["duplicate_group_size"] == 1
    assert rows["c"]["credit_before_latency"] == pytest.approx(rows["c"]["quality_credit"])


def test_v05_zero_quality_response_cannot_grief_a_nearby_positive_correction():
    challenge, holdout, offset = _fixture()
    zero = offset(0.0)
    positive = offset(0.2)

    evidence = evaluate_round(
        challenge,
        [("zero", zero, 100), ("positive", positive, 200)],
        holdout,
        incentive_version=INCENTIVE_V05,
    )
    rows = _rows(evidence)

    assert rows["zero"]["quality_credit"] == 0.0
    assert rows["positive"]["quality_credit"] > 0.0
    assert rows["positive"]["duplicate_of"] is None
    assert rows["positive"]["credit_before_latency"] == pytest.approx(rows["positive"]["quality_credit"])


def test_v05_keeps_v04_overall_accuracy_guard():
    challenge, holdout, offset = _fixture()
    reversal = [*holdout[:8], *[{**r, "actual": r["inputs"]["pm25_model"] - 1.5} for r in holdout[8:]]]
    entries = [("a", offset(2.5), 200), ("b", offset(0.75), 300)]

    evidence = evaluate_round(challenge, entries, reversal, incentive_version=INCENTIVE_V05)
    rows = _rows(evidence)

    assert rows["a"]["mae"] > evidence["incumbent"]["mae"], "fixture must be overall-harmful"
    assert rows["a"]["raw_credit"] == 0.0
    assert rows["b"]["raw_credit"] > 0.0
    assert evidence["incentive_rules"]["overall_accuracy_guard"]
