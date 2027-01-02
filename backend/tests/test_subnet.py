import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import agent
import prediction

from aeroloop_subnet.chain import weights_by_uid
from aeroloop_subnet.chain_round import _uid_map
from aeroloop_subnet.client import btauth_header_factory, query_miner, query_miners
from aeroloop_subnet.fixtures import build_challenge, deterministic_pairs, fixture_document
from aeroloop_subnet.local_round import run as run_local_round
from aeroloop_subnet.miner import create_app, solve_challenge
from aeroloop_subnet.protocol import CorrectionResponse, commitment_hash, with_commitment
from aeroloop_subnet.real_fixture import IDENTITY_INCUMBENT_PARAMS, build_real_challenge
from aeroloop_subnet.validator import (
    _robust_window_credit,
    economics_block,
    evaluate_round,
    score_response,
    validate_params,
)
from aeroloop_subnet.validator_runner import load_miner_config, run_validator_round


def test_fixture_hides_holdout_from_challenge():
    challenge, holdout = build_challenge()
    tune_timestamps = {row.timestamp for row in challenge.tune}
    holdout_timestamps = {row["timestamp"] for row in holdout}
    assert tune_timestamps.isdisjoint(holdout_timestamps)
    assert all(row.actual is not None for row in challenge.tune)
    assert len(challenge.tune) == 16
    assert len(holdout) == 8
    assert challenge.synthetic is True


def test_real_fixture_hides_holdout_and_uses_measured_subject_key():
    challenge, holdout = build_real_challenge()
    tune_timestamps = {row.timestamp for row in challenge.tune}
    holdout_timestamps = {row["timestamp"] for row in holdout}
    assert tune_timestamps.isdisjoint(holdout_timestamps)
    assert challenge.synthetic is False
    assert "sensor.community" in challenge.data_source
    assert "Luchtmeetnet" in challenge.data_source
    assert len(challenge.tune) == 128
    assert len(holdout) == 65
    assert all("pm25_subject" in row.inputs for row in challenge.tune)
    assert all("pm25_model" not in row.inputs for row in challenge.tune)
    assert all(row.actual is not None and row.actual >= 0 for row in challenge.tune)


def test_parametric_correction_supports_measured_subject_series():
    features = {
        "pm25_subject": 10.0,
        "humidity": 50.0,
        "wind_speed": 5.0,
        "precipitation": 0.0,
    }
    assert prediction.predict("v2-improved", features, IDENTITY_INCUMBENT_PARAMS) == 10.0


def test_real_fixture_heuristic_improves_on_identity_incumbent_holdout():
    challenge, holdout = build_real_challenge()
    response = solve_challenge(challenge)
    scored = score_response(challenge, response, holdout)
    incumbent = agent._score(challenge.incumbent_params, holdout)

    assert scored["status"] == "scored"
    assert scored["metrics"]["mae"] < incumbent["mae"] * 0.5
    assert incumbent["mae"] > 1.0


def test_median_window_credit_rejects_isolated_single_window_improvement():
    def rows(values):
        return [{"improvement": value} for value in values]
    assert _robust_window_credit(rows([5.0, 0.0, 0.0])) == 0.0
    assert _robust_window_credit(rows([5.0, 4.0, -1.0])) == 4.0
    assert _robust_window_credit(rows([-1.0, -2.0, -3.0])) == 0.0


def test_miner_response_is_committed_and_scores_perfectly_on_fixture():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)

    assert response.commitment_sha256 == commitment_hash(response)
    assert set(response.params) == {"scale", "humidity_coef", "wind_coef", "precip_coef", "bias"}

    scored = score_response(challenge, response, holdout)
    assert scored["status"] == "scored"
    assert scored["errors"] == []
    assert scored["metrics"]["n"] == len(holdout)
    assert scored["metrics"]["mae"] == 0


def test_conservative_miner_strategy_differs_from_reference_and_scores():
    challenge, holdout = build_challenge()
    reference = solve_challenge(challenge)
    conservative = solve_challenge(challenge, strategy="conservative")

    assert conservative.model != reference.model
    assert conservative.params != reference.params
    scored = score_response(challenge, conservative, holdout)
    assert scored["status"] == "scored"
    assert 0 < scored["metrics"]["mae"] < agent._score(challenge.incumbent_params, holdout)["mae"]


def test_validate_params_rejects_missing_unknown_nonfinite_and_out_of_bounds():
    errors = validate_params({
        "scale": 99.0,
        "humidity_coef": float("nan"),
        "wind_coef": 0.0,
        "precip_coef": 0.0,
        "unexpected": 1.0,
    })
    assert any("missing params" in error for error in errors)
    assert any("unknown params" in error for error in errors)
    assert any("outside" in error for error in errors)
    assert any("not finite" in error for error in errors)


def test_validator_round_rewards_first_and_zeroes_copycat():
    challenge, holdout = build_challenge()
    first = solve_challenge(challenge)
    copycat = first.model_copy()

    evidence = evaluate_round(challenge, [("first", first), ("copycat", copycat)], holdout)
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}

    assert evidence["incumbent"]["mae"] > 0
    assert by_miner["first"]["weight"] == 1.0
    assert by_miner["first"]["raw_credit"] > 0
    assert by_miner["copycat"]["weight"] == 0.0
    assert by_miner["copycat"]["duplicate_of"] == "first"
    assert evidence["weights"] == {"first": 1.0, "copycat": 0.0}
    assert len(evidence["challenge_sha256"]) == 64
    assert len(evidence["holdout_sha256"]) == 64
    assert evidence["holdout_reveal"] == holdout
    assert by_miner["first"]["params"]["bias"] is not None
    assert "not measurements" in " ".join(evidence["integrity_notes"])


def test_near_duplicate_parameters_are_zeroed_even_when_not_exact():
    challenge, holdout = build_challenge()
    first = solve_challenge(challenge)
    near_params = dict(first.params)
    near_params["bias"] += 0.001
    near = with_commitment(first.model_copy(update={"params": near_params, "commitment_sha256": ""}))

    evidence = evaluate_round(challenge, [("first", first), ("near-copy", near)], holdout)
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}

    assert by_miner["first"]["weight"] == 1.0
    assert by_miner["near-copy"]["weight"] == 0.0
    assert by_miner["near-copy"]["duplicate_of"] == "first"
    assert by_miner["near-copy"]["duplicate_penalty"] is True
    assert by_miner["near-copy"]["duplicate_distance"] is not None


def test_duplicate_group_winner_uses_measured_latency_before_completion_order():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)

    evidence = evaluate_round(
        challenge,
        [("slow-first", response, 5000, 0), ("fast-copy", response, 100, 1)],
        holdout,
    )
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}

    assert by_miner["fast-copy"]["weight"] == 1.0
    assert by_miner["slow-first"]["weight"] == 0.0
    assert by_miner["slow-first"]["duplicate_of"] == "fast-copy"


def test_zero_improvement_receives_zero_weight_not_participation_credit():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)
    incumbent_response = with_commitment(response.model_copy(update={
        "params": dict(challenge.incumbent_params),
        "commitment_sha256": "",
    }))

    evidence = evaluate_round(challenge, [("incumbent-copy", incumbent_response)], holdout)
    row = evidence["miners"][0]

    assert row["mae"] == evidence["incumbent"]["mae"]
    assert row["quality_credit"] == 0.0
    assert row["raw_credit"] == 0.0
    assert row["weight"] == 0.0
    assert evidence["weights"] == {"incumbent-copy": 0.0}


def test_latency_is_small_visible_credit_multiplier_not_quality_override():
    challenge, holdout = build_challenge()
    fast = solve_challenge(challenge)
    far_params = dict(fast.params)
    far_params["precip_coef"] = 4.0  # far away in parameter space, but precipitation is zero in this fixture
    slow = with_commitment(fast.model_copy(update={"params": far_params, "commitment_sha256": ""}))

    evidence = evaluate_round(
        challenge,
        [("fast", fast, 100, 0), ("slow", slow, 5000, 1)],
        holdout,
    )
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}

    assert by_miner["fast"]["duplicate_of"] is None
    assert by_miner["slow"]["duplicate_of"] is None
    assert by_miner["fast"]["quality_credit"] == pytest.approx(by_miner["slow"]["quality_credit"])
    assert by_miner["fast"]["latency_factor"] == 1.0
    assert by_miner["slow"]["latency_factor"] == pytest.approx(0.92)
    assert by_miner["slow"]["raw_credit"] == pytest.approx(by_miner["fast"]["raw_credit"] * 0.92)
    assert evidence["incentive_rules"]["latency_weight"] == 0.1


def test_validator_rejects_tampered_commitment():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)
    tampered = response.model_copy(update={"commitment_sha256": "0" * 64})

    scored = score_response(challenge, tampered, holdout)
    assert scored["status"] == "invalid"
    assert scored["commitment_matches"] is False
    assert any("commitment hash" in error for error in scored["errors"])


def test_miner_http_endpoint_round_trip(monkeypatch):
    monkeypatch.delenv("AEROLOOP_SUBNET_AUTH", raising=False)
    challenge, _ = build_challenge()
    with TestClient(create_app()) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["auth"] is False

        posted = client.post("/correct", content=challenge.model_dump_json())
        assert posted.status_code == 200
        response = CorrectionResponse.model_validate(posted.json())
        assert response.challenge_id == challenge.challenge_id
        assert response.commitment_sha256 == commitment_hash(response)


def test_validator_http_client_round_trip(monkeypatch):
    monkeypatch.delenv("AEROLOOP_SUBNET_AUTH", raising=False)
    challenge, holdout = build_challenge()
    transport = httpx.ASGITransport(app=create_app())

    response, latency_ms = asyncio.run(query_miner("http://fixture-miner", challenge, transport=transport))
    assert latency_ms >= 0
    scored = score_response(challenge, response, holdout)
    assert scored["status"] == "scored"
    assert scored["metrics"]["mae"] == 0


def test_validator_fanout_preserves_duplicate_and_transport_error(monkeypatch):
    monkeypatch.delenv("AEROLOOP_SUBNET_AUTH", raising=False)
    monkeypatch_challenge, holdout = build_challenge()
    transport = httpx.ASGITransport(app=create_app())
    endpoints = {"first": "http://fixture-miner", "copycat": "http://fixture-miner"}

    async def run():
        return await query_miners(endpoints, monkeypatch_challenge, transport=transport)

    results = asyncio.run(run())
    evidence = evaluate_round(monkeypatch_challenge, results + [("offline", None)], holdout)
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}
    duplicate_rows = [by_miner["first"], by_miner["copycat"]]
    winner = next(row for row in duplicate_rows if row["weight"] == 1.0)
    loser = next(row for row in duplicate_rows if row["weight"] == 0.0)
    assert loser["duplicate_of"] == winner["miner_id"]
    assert by_miner["offline"]["status"] == "transport_error"
    assert by_miner["offline"]["weight"] == 0.0


def test_validator_runner_persists_live_fanout_evidence(tmp_path, monkeypatch):
    monkeypatch.delenv("AEROLOOP_SUBNET_AUTH", raising=False)
    miners_path = tmp_path / "miners.json"
    miners_path.write_text(json.dumps([
        {"id": "first", "url": "http://fixture-miner"},
        {"id": "copycat", "url": "http://fixture-miner"},
    ]))
    miners = load_miner_config(str(miners_path))
    challenge, holdout = build_challenge()
    transport = httpx.ASGITransport(app=create_app())

    evidence = run_validator_round(challenge, holdout, miners, transport=transport)
    assert evidence["runner"]["kind"] == "live_http_fanout"
    assert evidence["runner"]["endpoint_count"] == 2
    assert sorted(evidence["weights"].values()) == [0.0, 1.0]
    by_miner = {row["miner_id"]: row for row in evidence["miners"]}
    winner = next(row for row in by_miner.values() if row["weight"] == 1.0)
    loser = next(row for row in by_miner.values() if row["weight"] == 0.0)
    assert loser["duplicate_of"] == winner["miner_id"]
    assert all(row["endpoint_url"] == "http://fixture-miner" for row in evidence["miners"])
    assert all(row["latency_ms"] is not None for row in evidence["miners"])


def test_empty_holdout_is_unscorable_not_zero_error():
    challenge, _ = build_challenge()
    response = solve_challenge(challenge)
    scored = score_response(challenge, response, [])
    assert scored["status"] == "invalid"
    assert any("no scorable holdout rows" in error for error in scored["errors"])


def test_evidence_weights_map_to_chain_uids():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)
    evidence = evaluate_round(challenge, [("miner-a", response)], holdout)

    assert weights_by_uid(evidence, {"miner-a": 7}) == {7: 1.0}
    try:
        weights_by_uid(evidence, {})
    except ValueError as exc:
        assert "miner-a" in str(exc)
    else:
        raise AssertionError("missing UID mapping should fail closed")


def test_all_zero_evidence_weights_fail_closed_before_chain_submission():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)
    incumbent_response = with_commitment(response.model_copy(update={
        "params": dict(challenge.incumbent_params),
        "commitment_sha256": "",
    }))
    evidence = evaluate_round(challenge, [("miner-a", incumbent_response)], holdout)

    try:
        weights_by_uid(evidence, {"miner-a": 1})
    except ValueError as exc:
        assert "all-zero" in str(exc)
    else:
        raise AssertionError("all-zero evidence weights should fail closed")


def test_chain_round_uid_map_requires_all_miners():
    assert _uid_map([
        {"id": "miner-a", "uid": 1},
        {"id": "miner-b", "uid": "2"},
    ]) == {"miner-a": 1, "miner-b": 2}
    try:
        _uid_map([{"id": "miner-a"}, {"id": "miner-b", "uid": 2}])
    except ValueError as exc:
        assert "miner-a" in str(exc)
    else:
        raise AssertionError("missing UID should fail closed")


def test_btauth_signed_http_round_trip(tmp_path, monkeypatch):
    bt = pytest.importorskip("bittensor")
    validator = bt.Wallet(name="validator", hotkey="default", path=str(tmp_path))
    validator.create_new_coldkey(use_password=False, suppress=True)
    validator.create_new_hotkey(use_password=False, suppress=True)
    miner = bt.Wallet(name="miner", hotkey="default", path=str(tmp_path))
    miner.create_new_coldkey(use_password=False, suppress=True)
    miner.create_new_hotkey(use_password=False, suppress=True)

    monkeypatch.setenv("AEROLOOP_SUBNET_AUTH", "1")
    monkeypatch.setenv("AEROLOOP_MINER_HOTKEY", miner.hotkey.ss58_address)
    monkeypatch.setenv("AEROLOOP_TRUSTED_VALIDATORS", validator.hotkey.ss58_address)
    challenge, holdout = build_challenge()
    transport = httpx.ASGITransport(app=create_app())
    sign = btauth_header_factory(validator, miner.hotkey.ss58_address)

    response, _ = asyncio.run(query_miner(
        "http://fixture-miner", challenge, transport=transport, header_factory=sign,
    ))
    assert score_response(challenge, response, holdout)["status"] == "scored"

    with pytest.raises(httpx.HTTPStatusError) as excinfo:
        asyncio.run(query_miner("http://fixture-miner", challenge, transport=transport))
    assert excinfo.value.response.status_code == 401


def test_local_round_writes_replayable_evidence(tmp_path):
    out = tmp_path / "evidence.json"
    evidence = run_local_round(str(out))
    loaded = json.loads(out.read_text())
    assert loaded["kind"] == "aeroloop-subnet-round-evidence"
    assert loaded["challenge"]["holdout_n"] == 8
    assert evidence["weights"]["reference-heuristic"] == 1.0
    assert evidence["weights"]["copycat"] == 0.0


def test_fixture_document_is_explicitly_synthetic():
    doc = fixture_document()
    assert doc["synthetic"] is True
    assert doc["challenge"]["data_source"] == "deterministic_fixture"
    assert len(doc["hidden_holdout"]) == 8
    assert len(deterministic_pairs()) == 24


def test_robust_miner_uses_huber_strategy():
    challenge, _holdout = build_challenge()
    response = solve_challenge(challenge, strategy="robust")
    assert response.model == "deterministic-adaptive-robust-weather-v1"
    assert response.challenge_id == challenge.challenge_id
    assert set(response.params) >= {"scale", "bias"}


def test_economics_block_defaults_to_honest_testnet_zero():
    block = economics_block()
    assert block["kind"] == "aeroloop-subnet-economics-v1"
    assert block["buyer_revenue_usd"] == 0.0
    assert block["token_emissions_value_usd"] is None
    assert block["registration_fees_usd"] is None
    assert block["revenue_to_emissions_ratio"] is None
    assert block["coverage"] == "no_buyer_revenue_recorded"


def test_economics_block_ratio_and_coverage_labels():
    covered = economics_block(buyer_revenue_usd=150.0, token_emissions_value_usd=100.0)
    assert covered["revenue_to_emissions_ratio"] == 1.5
    assert covered["coverage"] == "buyer_revenue_covers_emissions"

    short = economics_block(buyer_revenue_usd=25.0, token_emissions_value_usd=100.0)
    assert short["revenue_to_emissions_ratio"] == 0.25
    assert short["coverage"] == "emissions_exceed_buyer_revenue"

    zero_buyer = economics_block(buyer_revenue_usd=0.0, token_emissions_value_usd=100.0)
    assert zero_buyer["revenue_to_emissions_ratio"] == 0.0
    assert zero_buyer["coverage"] == "emissions_exceed_buyer_revenue"

    unvalued = economics_block(buyer_revenue_usd=10.0)
    assert unvalued["revenue_to_emissions_ratio"] is None
    assert unvalued["coverage"] == "buyer_revenue_recorded_emissions_unvalued"

    with pytest.raises(ValueError):
        economics_block(buyer_revenue_usd=-1.0)
    with pytest.raises(ValueError):
        economics_block(token_emissions_value_usd=float("nan"))


def test_evaluate_round_evidence_carries_economics_block():
    challenge, holdout = build_challenge()
    response = solve_challenge(challenge)

    default = evaluate_round(challenge, [("miner-a", response)], holdout)
    assert default["economics"]["buyer_revenue_usd"] == 0.0
    assert default["economics"]["revenue_to_emissions_ratio"] is None
    assert any("buyer revenue" in note for note in default["integrity_notes"])

    paid = evaluate_round(
        challenge, [("miner-a", response)], holdout,
        buyer_revenue_usd=200.0, token_emissions_value_usd=100.0,
        registration_fees_usd=5.0,
    )
    assert paid["economics"]["buyer_revenue_usd"] == 200.0
    assert paid["economics"]["registration_fees_usd"] == 5.0
    assert paid["economics"]["revenue_to_emissions_ratio"] == 2.0
    assert paid["economics"]["coverage"] == "buyer_revenue_covers_emissions"
    # weights/fees never inflate the buyer-revenue figure
    assert paid["weights"] == default["weights"]


def test_local_round_evidence_records_zero_buyer_revenue(tmp_path):
    out = tmp_path / "evidence.json"
    run_local_round(str(out))
    loaded = json.loads(out.read_text())
    assert loaded["economics"]["buyer_revenue_usd"] == 0.0
    assert loaded["economics"]["coverage"] == "no_buyer_revenue_recorded"


def test_seeded_conservative_requires_seed(monkeypatch):
    monkeypatch.delenv("AEROLOOP_MINER_SEED", raising=False)
    challenge, _holdout = build_challenge()
    with pytest.raises(ValueError, match="AEROLOOP_MINER_SEED"):
        solve_challenge(challenge, strategy="seeded-conservative")


def test_seeded_conservative_is_deterministic_distinct_and_scores(monkeypatch):
    monkeypatch.setenv("AEROLOOP_MINER_SEED", "test-secret-seed")
    challenge, holdout = build_challenge()
    first = solve_challenge(challenge, strategy="seeded-conservative")
    second = solve_challenge(challenge, strategy="seeded-conservative")
    public = solve_challenge(challenge, strategy="conservative")

    assert first.model == "deterministic-seeded-conservative-interpolation-v1"
    assert first.params == second.params
    assert first.params != public.params
    assert score_response(challenge, first, holdout)["status"] == "scored"

    monkeypatch.setenv("AEROLOOP_MINER_SEED", "other-test-secret-seed")
    other = solve_challenge(challenge, strategy="seeded-conservative")
    assert other.params != first.params
