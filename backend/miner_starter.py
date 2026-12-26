"""Independent starter miner for the AeroLoop correction subnet.

Runs from a fresh clone with only requirements-subnet.txt installed: no wallet,
database, or other AeroLoop service is needed to answer challenges. The solver
is deliberately simple — a clamped median offset on the subject or model series
— so new miners can replace `fit` and `MODEL` without touching the verifier,
protocol, or authentication boundary.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from statistics import median
from typing import Dict

import httpx
import uvicorn

from aeroloop_subnet.client import query_miner
from aeroloop_subnet.fixtures import build_challenge
from aeroloop_subnet.miner import auth_enabled, create_app
from aeroloop_subnet.protocol import (
    PROTOCOL_VERSION,
    CorrectionChallenge,
    CorrectionResponse,
    commitment_hash,
    with_commitment,
)
from aeroloop_subnet.validator import validate_params

MODEL = "starter-median-offset-v1"
BIAS_LIMIT = 10.0


def fit(challenge: CorrectionChallenge) -> Dict[str, float]:
    """Fit a clamped median additive offset; all other terms stay neutral."""
    residuals = []
    field = challenge.species.lower() + ("_model" if challenge.synthetic else "_subject")
    for row in challenge.tune:
        value = row.inputs.get(field)
        if (not isinstance(value, (int, float)) or not math.isfinite(value)
                or row.actual is None or not math.isfinite(row.actual)):
            raise ValueError("expected finite subject and reference values")
        residuals.append(row.actual - value)
    return dict(
        scale=1.0,
        humidity_coef=0.0,
        wind_coef=0.0,
        precip_coef=0.0,
        bias=max(-BIAS_LIMIT, min(BIAS_LIMIT, median(residuals))),
    )


def solve(challenge: CorrectionChallenge) -> CorrectionResponse:
    if challenge.protocol_version != PROTOCOL_VERSION:
        raise ValueError("unsupported protocol version")
    params = fit(challenge)
    errors = validate_params(params)
    if errors:
        raise ValueError("; ".join(errors))
    return with_commitment(CorrectionResponse(
        challenge_id=challenge.challenge_id,
        params=params,
        model=MODEL,
    ))


def trusted_validators() -> list[str]:
    return [v.strip() for v in os.getenv("AEROLOOP_TRUSTED_VALIDATORS", "").split(",") if v.strip()]


def serve(args: argparse.Namespace) -> None:
    host = "127.0.0.1"
    if args.public:
        if not auth_enabled():
            raise SystemExit("--public requires AEROLOOP_SUBNET_AUTH=1 signed-request verification")
        if not os.getenv("AEROLOOP_MINER_HOTKEY", "").strip():
            raise SystemExit("--public requires a non-blank AEROLOOP_MINER_HOTKEY")
        if not trusted_validators():
            raise SystemExit("--public requires at least one AEROLOOP_TRUSTED_VALIDATORS hotkey")
        host = "0.0.0.0"
    app = create_app(solver=solve, strategy_name=MODEL)
    uvicorn.run(app, host=host, port=args.port)


def check() -> None:
    """Exercise the solver against the synthetic fixture over ASGI transport."""
    if auth_enabled():
        raise SystemExit("Run the offline check with AEROLOOP_SUBNET_AUTH=0 in this process only")
    challenge, _ = build_challenge()
    app = create_app(solver=solve, strategy_name=MODEL)
    response, latency_ms = asyncio.run(query_miner(
        "http://starter",
        challenge,
        transport=httpx.ASGITransport(app=app),
    ))
    if response.challenge_id != challenge.challenge_id:
        raise SystemExit("response challenge_id mismatch")
    if response.commitment_sha256 != commitment_hash(response):
        raise SystemExit("response commitment does not match canonical payload")
    print(json.dumps({
        "status": "ok",
        "model": response.model,
        "challenge_id": challenge.challenge_id,
        "synthetic": challenge.synthetic,
        "tune_rows": len(challenge.tune),
        "params": response.params,
        "commitment_sha256": response.commitment_sha256,
        "latency_ms": latency_ms,
    }, indent=2, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="run an offline self-check and exit")
    parser.add_argument("--port", type=int, default=8917)
    parser.add_argument(
        "--public",
        action="store_true",
        help="bind 0.0.0.0; requires AEROLOOP_SUBNET_AUTH plus hotkey/trusted-validator config",
    )
    args = parser.parse_args()
    if args.check:
        check()
        return
    serve(args)


if __name__ == "__main__":
    main()
