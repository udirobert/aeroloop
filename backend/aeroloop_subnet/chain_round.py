"""Run a signed validator round and optionally submit its weights to chain."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from .chain import set_weights_from_evidence, weights_by_uid
from .fixtures import build_challenge
from .real_fixture import build_real_challenge
from .validator_runner import (
    header_factories_from_wallet,
    load_miner_config,
    run_validator_round,
    write_evidence,
)


def _jsonable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, bytes):
        return "0x" + value.hex()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "to_dict"):
        return _jsonable(value.to_dict())
    if hasattr(value, "__dict__"):
        return _jsonable({k: v for k, v in vars(value).items() if not k.startswith("_")})
    return str(value)


def _extrinsic_fields(result: Any) -> Dict[str, Any]:
    error = getattr(result, "error", None)
    return {
        "success": getattr(result, "success", None),
        "message": getattr(result, "message", None),
        "block_hash": getattr(result, "block_hash", None),
        "extrinsic_id": getattr(result, "extrinsic_id", None),
        "explorer_url": getattr(result, "explorer_url", None),
        "fee": _jsonable(getattr(result, "fee", None)),
        "error": _jsonable(
            {
                "message": getattr(error, "message", None),
                "name": getattr(error, "name", None),
                "code": getattr(error, "code", None),
            }
            if error is not None
            else None
        ),
    }


def _exception_fields(exc: Exception) -> Dict[str, Any]:
    return {
        "type": type(exc).__name__,
        "message": str(exc),
    }


def _uid_map(miners: List[Dict[str, Any]]) -> Dict[str, int]:
    missing = [miner["id"] for miner in miners if miner.get("uid") is None]
    if missing:
        raise ValueError(f"missing chain uid for miners: {', '.join(missing)}")
    return {miner["id"]: int(miner["uid"]) for miner in miners}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--miners", required=True, help="JSON list of {id,url,hotkey,uid}")
    parser.add_argument("--out", required=True, help="write evidence JSON here")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--wallet", default="aeroloop-test-owner")
    parser.add_argument("--validator-hotkey", default="owner")
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--fixture", choices=["synthetic", "real"], default="synthetic")
    parser.add_argument("--set-weights", action="store_true")
    parser.add_argument("--no-auth", action="store_true", help="debug only; testnet miners should require auth")
    args = parser.parse_args()

    miners = load_miner_config(args.miners)
    header_factories = None
    if not args.no_auth:
        import bittensor as bt

        wallet = bt.Wallet(
            name=args.wallet,
            hotkey=args.validator_hotkey,
            path=str(Path(args.wallet_path).expanduser()),
        )
        header_factories = header_factories_from_wallet(wallet, miners)

    challenge, holdout = build_real_challenge() if args.fixture == "real" else build_challenge()
    evidence = run_validator_round(
        challenge,
        holdout,
        miners,
        header_factories=header_factories,
        timeout=args.timeout,
    )

    chain_evidence: Dict[str, Any] = {"netuid": args.netuid, "weights_submitted": False}
    if args.set_weights:
        uid_map = _uid_map(miners)
        try:
            chain_evidence["uid_weights"] = weights_by_uid(evidence, uid_map)
            result = set_weights_from_evidence(
                evidence,
                uid_map,
                args.netuid,
                wallet=args.wallet,
                hotkey=args.validator_hotkey,
                network="test",
            )
        except Exception as exc:
            chain_evidence["set_weights_exception"] = _exception_fields(exc)
        else:
            chain_evidence["weights_submitted"] = bool(getattr(result, "success", False))
            chain_evidence["set_weights_result"] = _extrinsic_fields(result)
    evidence["chain"] = chain_evidence
    write_evidence(evidence, args.out)
    print(json.dumps({
        "status": "ok",
        "out": args.out,
        "weights": evidence["weights"],
        "chain": chain_evidence,
    }, indent=2, sort_keys=True))
    if args.set_weights and not chain_evidence["weights_submitted"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
