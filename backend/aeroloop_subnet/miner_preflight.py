"""Operator preflight: check one approved candidate miner endpoint.

Sends tune-only synthetic challenges (never holdout data, never scoring) to a
single explicitly operator-approved URL before a wave. Unsigned checks are
localhost-only; any public numeric endpoint requires btauth/1 signed requests
plus a negative control proving unsigned traffic is refused. This is an
endpoint/synthetic compatibility check — it does not prove ownership, accuracy,
or wave eligibility.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from pydantic import ValidationError

from .client import HeaderFactory, btauth_header_factory, query_miner
from .fixtures import build_challenge
from .miner_discovery import public_endpoint
from .protocol import PROTOCOL_VERSION, commitment_hash
from .validator import validate_params


def _endpoint_kind(url: str) -> str:
    """Classify the URL before any request or wallet access."""
    if (isinstance(url, str)
            and re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]{0,4}", url)
            and int(url.rsplit(":", 1)[1]) <= 65535):
        return "local"
    public_endpoint(url)  # raises for non-global or non-canonical forms
    return "public"


async def _negative_control(
    url: str,
    transport: Optional[httpx.AsyncBaseTransport],
    timeout: float,
) -> int:
    body = build_challenge()[0].model_dump_json().encode("utf-8")
    async with httpx.AsyncClient(
        base_url=url,
        timeout=timeout,
        transport=transport,
        trust_env=False,
        follow_redirects=False,
    ) as client:
        response = await client.post("/correct", content=body, headers={"content-type": "application/json"})
    return response.status_code


async def preflight(
    url: str,
    *,
    header_factory: Optional[HeaderFactory] = None,
    timeout: float = 10.0,
    transport: Optional[httpx.AsyncBaseTransport] = None,
) -> Dict[str, Any]:
    """Run the preflight checks; raises ValueError/httpx errors on failure."""
    kind = _endpoint_kind(url)
    if header_factory is None and kind != "local":
        raise ValueError("unsigned preflight is allowed only on http://127.0.0.1:<port>")

    checks: List[Dict[str, Any]] = []
    async with httpx.AsyncClient(
        base_url=url,
        timeout=timeout,
        transport=transport,
        trust_env=False,
        follow_redirects=False,
    ) as client:
        health = await client.get("/health")
    health.raise_for_status()
    document = health.json()
    if not isinstance(document, dict):
        raise ValueError("health check failed: non-object response")
    if document.get("status") != "ok" or document.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError("health check failed: unexpected status or protocol_version")
    auth = document.get("auth")
    if not isinstance(auth, bool) or auth != (header_factory is not None):
        raise ValueError("health check failed: auth flag does not match preflight mode")
    checks.append({"check": "health", "status": "ok", "auth": auth})

    signed = header_factory is not None
    if signed:
        status = await _negative_control(url, transport, timeout)
        if status not in (401, 403):
            raise ValueError(f"unsigned negative control returned HTTP {status}, expected 401/403")
        checks.append({"check": "unsigned_rejected", "status": "ok", "http_status": status})

    base, _ = build_challenge()
    for species in ("PM25", "PM10"):
        challenge = base.model_copy(
            deep=True, update={"species": species, "challenge_id": f"preflight-{species.lower()}-{uuid4().hex}"}
        )
        if species == "PM10":
            for row in challenge.tune:
                row.inputs["pm10_model"] = row.inputs.pop("pm25_model")
        post_transport = transport if transport is not None else httpx.AsyncHTTPTransport(trust_env=False)
        response, latency = await query_miner(
            url, challenge, timeout=timeout, transport=post_transport, header_factory=header_factory
        )
        if (response.protocol_version != PROTOCOL_VERSION or response.challenge_id != challenge.challenge_id
                or not response.model.strip() or validate_params(response.params)
                or response.commitment_sha256 != commitment_hash(response)):
            raise ValueError(f"{species} invalid response, parameters or commitment")
        checks.append({
            "check": f"synthetic_{species.lower()}",
            "status": "ok",
            "challenge_id": challenge.challenge_id,
            "model": response.model,
            "latency_ms": latency,
            "commitment_sha256": response.commitment_sha256,
        })

    return {
        "status": "ok",
        "synthetic": True,
        "competition_evidence": False,
        "signed_requests": signed,
        "checks": checks,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="single approved endpoint URL")
    parser.add_argument("--receiver", help="miner hotkey SS58 for signed mode")
    parser.add_argument("--wallet", help="validator wallet coldkey name")
    parser.add_argument("--validator-hotkey", help="validator wallet hotkey name")
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args(argv)

    try:
        kind = _endpoint_kind(args.url)
        signed = any((v or "").strip() for v in (args.receiver, args.wallet, args.validator_hotkey))
        if kind == "public" and not signed:
            raise ValueError("public endpoints require --receiver --wallet --validator-hotkey")
        if signed and not all((v or "").strip() for v in
                              (args.receiver, args.wallet, args.validator_hotkey)):
            raise ValueError("signed mode requires --receiver, --wallet and --validator-hotkey together")

        header_factory: Optional[HeaderFactory] = None
        if signed:
            try:
                import bittensor as bt
            except ImportError as exc:
                raise ValueError("bittensor package is required for signed preflight") from exc
            wallet = bt.Wallet(
                name=args.wallet,
                hotkey=args.validator_hotkey,
                path=str(Path(args.wallet_path).expanduser()),
            )
            header_factory = btauth_header_factory(wallet, args.receiver)

        result = asyncio.run(preflight(args.url, header_factory=header_factory, timeout=args.timeout))
    except ValidationError:
        print(json.dumps({"status": "error", "error": "invalid response schema"}, indent=2))
        return 1
    except (ValueError, httpx.HTTPError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
