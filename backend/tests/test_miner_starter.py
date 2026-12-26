import argparse
import asyncio

import httpx
import pytest
import uvicorn

import miner_starter
from aeroloop_subnet.client import btauth_header_factory, query_miner
from aeroloop_subnet.fixtures import build_challenge
from aeroloop_subnet.miner import create_app
from aeroloop_subnet.protocol import (
    CorrectionChallenge,
    CorrectionExample,
    commitment_hash,
)
from aeroloop_subnet.real_fixture import IDENTITY_INCUMBENT_PARAMS


def measured_challenge(species, pairs):
    field = species.lower() + "_subject"
    rows = [
        CorrectionExample(
            station_id="sc:1",
            timestamp=f"2026-01-01T{index:02d}:00:00+00:00",
            inputs={field: value, "humidity": 50.0, "wind_speed": 5.0, "precipitation": 0.0},
            actual=actual,
        )
        for index, (value, actual) in enumerate(pairs)
    ]
    return CorrectionChallenge(
        challenge_id="starter-test",
        created_at="2026-01-02T00:00:00+00:00",
        species=species,
        synthetic=False,
        data_source="test",
        tune_cutoff=rows[-1].timestamp,
        incumbent_version="identity",
        incumbent_params=dict(IDENTITY_INCUMBENT_PARAMS),
        tune=rows,
    )


def test_synthetic_fit_recovers_fixture_bias():
    challenge, _ = build_challenge()
    params = miner_starter.fit(challenge)
    assert params["bias"] == pytest.approx(1.5)
    response = miner_starter.solve(challenge)
    assert response.model == miner_starter.MODEL
    assert response.commitment_sha256 == commitment_hash(response)


def test_measured_subject_fit_for_pm25_and_pm10():
    for species in ("PM25", "PM10"):
        challenge = measured_challenge(species, [(10.0, 12.0)] * 6)
        assert miner_starter.fit(challenge)["bias"] == pytest.approx(2.0)


def test_median_offset_ignores_outliers_and_clamps():
    values = [(10.0, 11.5)] * 5 + [(10.0, 500.0)]
    challenge = measured_challenge("PM25", values)
    assert miner_starter.fit(challenge)["bias"] == pytest.approx(1.5)
    huge = measured_challenge("PM25", [(10.0, 500.0)] * 6)
    assert miner_starter.fit(huge)["bias"] == miner_starter.BIAS_LIMIT


def test_fit_rejects_missing_and_nonfinite_fields():
    challenge, _ = build_challenge()
    bad = challenge.tune[0].model_copy(update={"actual": float("nan")})
    broken = challenge.model_copy(update={"tune": [bad] + list(challenge.tune[1:])})
    with pytest.raises(ValueError, match="finite"):
        miner_starter.fit(broken)
    missing = challenge.tune[0].model_copy(update={"inputs": {"humidity": 50.0}})
    broken = challenge.model_copy(update={"tune": [missing] + list(challenge.tune[1:])})
    with pytest.raises(ValueError, match="finite"):
        miner_starter.fit(broken)


def test_solve_rejects_wrong_protocol_and_invalid_params(monkeypatch):
    challenge, _ = build_challenge()
    wrong = challenge.model_copy(update={"protocol_version": "other/9.9"})
    with pytest.raises(ValueError, match="protocol version"):
        miner_starter.solve(wrong)

    monkeypatch.setattr(miner_starter, "fit", lambda _c: {"scale": 99.0})
    with pytest.raises(ValueError, match="params"):
        miner_starter.solve(challenge)


def serve_args(public=False):
    return argparse.Namespace(public=public, port=8917)


def test_public_refuses_without_auth_and_keys(monkeypatch):
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))

    monkeypatch.delenv("AEROLOOP_SUBNET_AUTH", raising=False)
    with pytest.raises(SystemExit):
        miner_starter.serve(serve_args(public=True))

    monkeypatch.setenv("AEROLOOP_SUBNET_AUTH", "1")
    monkeypatch.delenv("AEROLOOP_MINER_HOTKEY", raising=False)
    with pytest.raises(SystemExit):
        miner_starter.serve(serve_args(public=True))

    monkeypatch.setenv("AEROLOOP_MINER_HOTKEY", "5TestHotkey")
    monkeypatch.delenv("AEROLOOP_TRUSTED_VALIDATORS", raising=False)
    with pytest.raises(SystemExit):
        miner_starter.serve(serve_args(public=True))
    assert calls == []

    monkeypatch.setenv("AEROLOOP_TRUSTED_VALIDATORS", "5Validator")
    miner_starter.serve(serve_args(public=True))
    assert calls[-1][1]["host"] == "0.0.0.0"


def test_private_serve_binds_localhost(monkeypatch):
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    miner_starter.serve(serve_args())
    assert calls[-1][1]["host"] == "127.0.0.1"


def test_starter_app_round_trip_and_unsigned_rejection(tmp_path, monkeypatch):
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
    challenge, _ = build_challenge()
    app = create_app(solver=miner_starter.solve, strategy_name=miner_starter.MODEL)
    transport = httpx.ASGITransport(app=app)
    sign = btauth_header_factory(validator, miner.hotkey.ss58_address)

    response, _ = asyncio.run(query_miner(
        "http://starter", challenge, transport=transport, header_factory=sign,
    ))
    assert response.model == miner_starter.MODEL
    assert response.commitment_sha256 == commitment_hash(response)

    with pytest.raises(httpx.HTTPStatusError) as excinfo:
        asyncio.run(query_miner("http://starter", challenge, transport=transport))
    assert excinfo.value.response.status_code == 401
