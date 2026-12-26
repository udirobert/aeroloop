import asyncio
import json

import httpx
import pytest

import miner_starter
from aeroloop_subnet import miner_preflight
from aeroloop_subnet.client import btauth_header_factory
from aeroloop_subnet.miner import create_app
from aeroloop_subnet.miner_preflight import preflight
from aeroloop_subnet.protocol import (
    PROTOCOL_VERSION,
    CorrectionChallenge,
    with_commitment,
)

LOCAL = "http://127.0.0.1:8917"


@pytest.fixture(autouse=True)
def _no_auth_env(monkeypatch):
    for key in ("AEROLOOP_SUBNET_AUTH", "AEROLOOP_MINER_HOTKEY", "AEROLOOP_TRUSTED_VALIDATORS"):
        monkeypatch.delenv(key, raising=False)


def run(coro):
    return asyncio.run(coro)


def local_app_transport():
    return httpx.ASGITransport(app=create_app(solver=miner_starter.solve, strategy_name=miner_starter.MODEL))


def test_unsigned_local_preflight_succeeds_both_species():
    result = run(preflight(LOCAL, transport=local_app_transport()))
    assert result["status"] == "ok"
    assert result["synthetic"] is True
    assert result["competition_evidence"] is False
    assert result["signed_requests"] is False
    species_checks = [c for c in result["checks"] if c["check"].startswith("synthetic_")]
    assert {c["check"] for c in species_checks} == {"synthetic_pm25", "synthetic_pm10"}
    assert all(c["model"] == miner_starter.MODEL for c in species_checks)
    assert all(len(c["commitment_sha256"]) == 64 for c in species_checks)


def test_public_url_refused_unsigned_without_http():
    transport = httpx.MockTransport(lambda request: pytest.fail("no HTTP expected"))
    with pytest.raises(ValueError, match="unsigned"):
        run(preflight("http://137.66.7.96:8917", transport=transport))


@pytest.mark.parametrize("url", [
    "http://miner.example.com:8917",
    "https://137.66.7.96:8917",
    "http://10.0.0.4:8917",
    "http://127.0.0.2:8917",   # alternate loopback is not an unsigned endpoint
    "http://127.0.0.1:8917/",  # trailing slash
    "http://137.66.7.96",
    "http://137.66.7.96:70000",
])
def test_nonstandard_urls_refused_before_requests(url):
    transport = httpx.MockTransport(lambda request: pytest.fail("no HTTP expected"))
    with pytest.raises(ValueError):
        run(preflight(url, transport=transport))


def signed_wallets(tmp_path, monkeypatch):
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
    return validator, miner


def test_signed_preflight_succeeds_with_unsigned_negative_control(tmp_path, monkeypatch):
    validator, miner = signed_wallets(tmp_path, monkeypatch)
    transport = httpx.ASGITransport(
        app=create_app(solver=miner_starter.solve, strategy_name=miner_starter.MODEL))
    sign = btauth_header_factory(validator, miner.hotkey.ss58_address)

    result = run(preflight(LOCAL, transport=transport, header_factory=sign))

    assert result["status"] == "ok" and result["signed_requests"] is True
    control = next(c for c in result["checks"] if c["check"] == "unsigned_rejected")
    assert control["http_status"] == 401


def test_signed_health_mismatch_fails(tmp_path):
    bt = pytest.importorskip("bittensor")
    validator = bt.Wallet(name="v", hotkey="default", path=str(tmp_path))
    validator.create_new_coldkey(use_password=False, suppress=True)
    validator.create_new_hotkey(use_password=False, suppress=True)
    # auth disabled app but signed preflight expects auth=true
    transport = local_app_transport()
    sign = btauth_header_factory(validator, "5" + "a" * 47)
    with pytest.raises(ValueError, match="auth"):
        run(preflight(LOCAL, transport=transport, header_factory=sign))


def test_unsigned_permissive_negative_control_fails(tmp_path, monkeypatch):
    validator, miner = signed_wallets(tmp_path, monkeypatch)
    sign = btauth_header_factory(validator, miner.hotkey.ss58_address)

    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={
                "status": "ok", "protocol_version": PROTOCOL_VERSION, "auth": True,
            })
        return httpx.Response(200, json={"detail": "x"})

    # endpoint claims auth but accepts unsigned requests
    with pytest.raises(ValueError, match="negative control"):
        run(preflight(LOCAL, transport=httpx.MockTransport(handler), header_factory=sign))


@pytest.mark.parametrize("key,value", [
    ("challenge_id", "wrong"),
    ("protocol_version", "wrong"),
    ("params", {"scale": 99.0}),
    ("commitment_sha256", "0" * 64),
])
def test_invalid_response_fails(key, value):
    def handler(request):
        if request.url.path == "/health":
            return httpx.Response(200, json={
                "status": "ok", "protocol_version": PROTOCOL_VERSION, "auth": False,
            })
        challenge = CorrectionChallenge.model_validate_json(request.content)
        response = miner_starter.solve(challenge).model_copy(update={key: value})
        if key != "commitment_sha256":
            response = with_commitment(response)
        return httpx.Response(200, json=response.model_dump(mode="json"))

    with pytest.raises(ValueError, match="invalid response"):
        run(preflight(LOCAL, transport=httpx.MockTransport(handler)))


def test_health_status_mismatch_fails():
    def handler(request):
        return httpx.Response(200, json={
            "status": "ok", "protocol_version": "other/9.9", "auth": False,
        })
    with pytest.raises(ValueError, match="protocol_version"):
        run(preflight(LOCAL, transport=httpx.MockTransport(handler)))


def test_network_failure_propagates():
    def handler(request):
        raise httpx.ConnectError("refused")
    with pytest.raises(httpx.HTTPError):
        run(preflight(LOCAL, transport=httpx.MockTransport(handler)))


def test_cli_unsigned_local(capsys, monkeypatch):
    captured = {}

    async def fake(url, *, header_factory=None, timeout=10.0, transport=None):
        captured["url"] = url
        return {"status": "ok", "signed_requests": False, "checks": []}

    monkeypatch.setattr(miner_preflight, "preflight", fake)
    assert miner_preflight.main(["--url", LOCAL]) == 0
    assert captured["url"] == LOCAL
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


def test_cli_public_requires_signed_and_complete_flags(capsys):
    assert miner_preflight.main(["--url", "http://137.66.7.96:8917"]) == 1
    assert "require --receiver" in capsys.readouterr().out
    assert miner_preflight.main([
        "--url", "http://137.66.7.96:8917", "--receiver", "5" + "x" * 47,
    ]) == 1
    assert "requires --receiver, --wallet and --validator-hotkey together" in capsys.readouterr().out
