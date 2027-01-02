"""Reference miner: deterministic parametric correction strategy."""
from __future__ import annotations

import hashlib
import os
from typing import Callable, Optional

from fastapi import FastAPI, HTTPException, Request
from pydantic import ValidationError

import agent

from .protocol import CorrectionChallenge, CorrectionResponse, PROTOCOL_VERSION, with_commitment


def seeded_conservative_fraction() -> float:
    seed = os.getenv("AEROLOOP_MINER_SEED", "")
    if not seed:
        raise ValueError("AEROLOOP_MINER_SEED is required for the seeded-conservative strategy")
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return 0.32 + (int.from_bytes(digest[:4], "big") / 2**32) * 0.08


def solve_challenge(
    challenge: CorrectionChallenge,
    strategy: str = "heuristic",
) -> CorrectionResponse:
    if challenge.protocol_version != PROTOCOL_VERSION:
        raise ValueError(f"unsupported protocol_version {challenge.protocol_version!r}")
    tune = [row.model_dump() for row in challenge.tune]
    if any(row.get("actual") is None for row in tune):
        raise ValueError("challenge tune rows must include reference truth")
    tune_errors = agent._errors_for(challenge.incumbent_params, tune)
    params = agent.heuristic_params(challenge.incumbent_params, tune_errors)
    model = "deterministic-heuristic-ols-v1"
    if strategy in {"conservative", "seeded-conservative"}:
        fraction = 0.5 if strategy == "conservative" else seeded_conservative_fraction()
        params = {
            key: challenge.incumbent_params[key] + (params[key] - challenge.incumbent_params[key]) * fraction
            for key in params
        }
        model = (
            "deterministic-conservative-interpolation-v1"
            if strategy == "conservative"
            else "deterministic-seeded-conservative-interpolation-v1"
        )
    elif strategy == "robust":
        params = agent.adaptive_robust_weather_params(challenge.incumbent_params, tune_errors)
        model = "deterministic-adaptive-robust-weather-v1"
    elif strategy != "heuristic":
        raise ValueError(f"unsupported miner strategy {strategy!r}")
    analysis = agent._fallback_analysis(tune_errors)
    response = CorrectionResponse(
        protocol_version=PROTOCOL_VERSION,
        challenge_id=challenge.challenge_id,
        params=params,
        analysis=analysis,
        model=model,
    )
    return with_commitment(response)


def miner_strategy() -> str:
    return os.getenv("AEROLOOP_MINER_STRATEGY", "heuristic")


def auth_enabled() -> bool:
    return os.getenv("AEROLOOP_SUBNET_AUTH", "").lower() in {"1", "true", "yes"}


async def verify_signed_request(request: Request) -> Optional[str]:
    """Verify btauth/1 when enabled; local replay fixtures run without chain identity."""
    if not auth_enabled():
        return None
    try:
        import bittensor as bt
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="bittensor package is required for subnet auth") from exc

    hotkey = os.getenv("AEROLOOP_MINER_HOTKEY")
    trusted = [v.strip() for v in os.getenv("AEROLOOP_TRUSTED_VALIDATORS", "").split(",") if v.strip()]
    if not hotkey or not trusted:
        raise HTTPException(
            status_code=500,
            detail="set AEROLOOP_MINER_HOTKEY and AEROLOOP_TRUSTED_VALIDATORS when auth is enabled",
        )

    bt.http_auth.configure_verifier(
        hotkey,
        trusted_sender_schemes={validator: bt.CRYPTO_SR25519 for validator in trusted},
    )
    body = await request.body()
    target = request.scope["raw_path"].decode()
    if request.scope["query_string"]:
        target += "?" + request.scope["query_string"].decode()
    try:
        caller = bt.http_auth.verify(
            request.headers,
            body,
            method=request.method,
            path=target,
            self_hotkey_ss58=hotkey,
        )
    except bt.http_auth.AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return caller.hotkey_ss58


def create_app(
    *,
    solver: Optional[Callable[[CorrectionChallenge], CorrectionResponse]] = None,
    strategy_name: Optional[str] = None,
) -> FastAPI:
    app = FastAPI(title="AeroLoop correction miner", version=PROTOCOL_VERSION)

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "protocol_version": PROTOCOL_VERSION,
            "auth": auth_enabled(),
            "strategy": strategy_name or miner_strategy(),
        }

    @app.post("/correct", response_model=CorrectionResponse)
    async def correct(request: Request) -> CorrectionResponse:
        await verify_signed_request(request)
        body = await request.body()
        try:
            challenge = CorrectionChallenge.model_validate_json(body)
            if solver is not None:
                return solver(challenge)
            return solve_challenge(challenge, strategy=miner_strategy())
        except ValidationError as exc:
            raise HTTPException(status_code=422, detail=exc.errors()) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return app


app = create_app()
