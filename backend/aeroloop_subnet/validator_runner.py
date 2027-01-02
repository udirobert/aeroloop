"""Validator runner for live HTTP fan-out and evidence persistence."""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import httpx

from .client import HeaderFactory, btauth_header_factory, query_miners
from .fixtures import build_challenge
from .protocol import CorrectionChallenge
from .validator import evaluate_round


def load_miner_config(path: str) -> List[Dict[str, str]]:
    miners = json.loads(Path(path).read_text())
    if not isinstance(miners, list) or not miners:
        raise ValueError("miner config must be a non-empty list")
    seen = set()
    for miner in miners:
        if not isinstance(miner, dict) or not miner.get("id") or not miner.get("url"):
            raise ValueError("each miner needs at least id and url")
        if miner["id"] in seen:
            raise ValueError(f"duplicate miner id {miner['id']}")
        seen.add(miner["id"])
    return miners


def header_factories_from_wallet(wallet: object, miners: List[Dict[str, str]]) -> Dict[str, HeaderFactory]:
    factories: Dict[str, HeaderFactory] = {}
    for miner in miners:
        hotkey = miner.get("hotkey")
        if not hotkey:
            raise ValueError(f"miner {miner['id']} needs hotkey when auth is enabled")
        factories[miner["id"]] = btauth_header_factory(wallet, hotkey)
    return factories


async def run_validator_round_async(
    challenge: CorrectionChallenge,
    holdout: List[Dict[str, Any]],
    miners: List[Dict[str, str]],
    transport: Optional[httpx.AsyncBaseTransport] = None,
    header_factories: Optional[Mapping[str, HeaderFactory]] = None,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    endpoints = {miner["id"]: miner["url"] for miner in miners}
    results = await query_miners(
        endpoints,
        challenge,
        timeout=timeout,
        transport=transport,
        header_factories=header_factories,
    )
    evidence = evaluate_round(challenge, results, holdout)
    by_id = {miner["id"]: miner for miner in miners}
    for row in evidence["miners"]:
        cfg = by_id[row["miner_id"]]
        row["endpoint_url"] = cfg["url"]
        if cfg.get("hotkey"):
            row["receiver_hotkey"] = cfg["hotkey"]
        if cfg.get("operator"):
            row["operator"] = cfg["operator"]
    evidence["runner"] = {
        "kind": "live_http_fanout",
        "endpoint_count": len(miners),
        "timeout_seconds": timeout,
        "auth": bool(header_factories),
    }
    return evidence


def run_validator_round(
    challenge: CorrectionChallenge,
    holdout: List[Dict[str, Any]],
    miners: List[Dict[str, str]],
    transport: Optional[httpx.AsyncBaseTransport] = None,
    header_factories: Optional[Mapping[str, HeaderFactory]] = None,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    return asyncio.run(run_validator_round_async(
        challenge, holdout, miners,
        transport=transport, header_factories=header_factories, timeout=timeout,
    ))


def write_evidence(evidence: Dict[str, Any], out: str) -> None:
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--miners", required=True, help="JSON list of {id,url,hotkey?}")
    parser.add_argument("--out", required=True, help="write evidence JSON here")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--auth", action="store_true", help="sign requests with btauth/1")
    parser.add_argument("--wallet", default="default", help="validator coldkey wallet name")
    parser.add_argument("--validator-hotkey", default="default", help="validator hotkey name")
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    args = parser.parse_args()

    miners = load_miner_config(args.miners)
    header_factories = None
    if args.auth:
        import bittensor as bt

        wallet = bt.Wallet(
            name=args.wallet,
            hotkey=args.validator_hotkey,
            path=str(Path(args.wallet_path).expanduser()),
        )
        header_factories = header_factories_from_wallet(wallet, miners)

    challenge, holdout = build_challenge()
    evidence = run_validator_round(
        challenge, holdout, miners,
        header_factories=header_factories, timeout=args.timeout,
    )
    write_evidence(evidence, args.out)
    print(json.dumps({
        "status": "ok",
        "out": args.out,
        "weights": evidence["weights"],
        "auth": bool(header_factories),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
