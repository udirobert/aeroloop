"""Check frozen rounds offline, or replay a channel receipt from testnet without a wallet."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import bittensor as bt
except ImportError:  # Offline validation does not need the chain SDK.
    bt = None

CHAIN_ANCHOR_KIND = "aeroloop-forward-round-bittensor-channel-commitment-v1"
RECOVERY_KIND = "aeroloop-forward-round-bittensor-recovery-v1"
PRETRUTH_KIND = "aeroloop-subnet-forward-round-pretruth-v1"
CALL = "Commitments.set_commitment_to"


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"timestamp must include a timezone: {value}")
    return dt.astimezone(timezone.utc)


def _target(anchor: dict, digest: str) -> dict:
    return {
        "netuid": anchor["netuid"],
        "mecid": anchor["mechid"],  # Runtime spelling, unlike the CLI flag.
        "channel": anchor["channel"],
        "hotkey": anchor["hotkey"],
        "info": {"fields": [{"Raw32": "0x" + digest}]},
    }


def _recovery(anchor: dict, digest: str, index: int) -> dict:
    block = anchor["block_info"]
    return {
        "kind": RECOVERY_KIND,
        "network": "test",
        "round_id": anchor["round_id"],
        "block_hash": block["hash"],
        "block_number": block["number"],
        "chain_timestamp": block["timestamp"],
        "extrinsic_index": index,
        "extrinsic_id": f"{block['number']}-{index:04d}",
        "call": CALL,
        "target": _target(anchor, digest),
        "events": ["Commitments.Commitment", "System.ExtrinsicSuccess"],
    }


async def read_chain_receipt(client: Any, anchor: dict, digest: str) -> dict:
    """Identify one successful call, not just a pallet name in a block summary."""
    expected = anchor["block_info"]
    block = await client.block_info(expected["number"])
    if (anchor["network"] != "test" or not block or block.number != expected["number"]
            or block.hash != expected["hash"] or block.timestamp != parse_time(expected["timestamp"])):
        raise ValueError("historical block does not match the saved anchor")
    target = _target(anchor, digest)
    matches = []
    for index, extrinsic in enumerate(block.extrinsics):
        call = (extrinsic or {}).get("call") or {}
        if (call.get("call_module"), call.get("call_function")) != ("Commitments", "set_commitment_to"):
            continue
        args = {arg["name"]: arg["value"] for arg in call["call_args"]}
        if all(args.get(key) == value for key, value in target.items()):
            matches.append(index)
    if len(matches) != 1:
        raise ValueError(f"expected one matching commitment call, found {len(matches)}")
    receipt = _recovery(anchor, digest, matches[0])
    events = await client.query(("System", "Events"), block_hash=block.hash)
    names = {
        f"{event['module_id']}.{event['event_id']}" for event in events
        if event["phase"] == "ApplyExtrinsic" and event["extrinsic_idx"] == matches[0]
    }
    if not names.issuperset(receipt["events"]) or "System.ExtrinsicFailed" in names:
        raise ValueError("no successful commitment at the matching index")
    record = await client.identity.channel_commitment(
        anchor["netuid"], anchor["mechid"], anchor["channel"], anchor["hotkey"], block=block.number,
    )
    if not record or record.block != block.number or record.data != "0x" + digest:
        raise ValueError("historical channel does not contain the frozen hash")
    return receipt


def _verify(directory: Path, forward: dict, recovery: dict | None) -> dict:
    metadata = forward["pretruth"]
    saved = metadata.get("bittensor_channel_commitment")
    if not saved:
        raise ValueError("missing Bittensor channel-commitment evidence")
    raw = (directory / "pretruth.json").read_bytes()
    frozen = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    anchor = json.loads((directory / "chain-anchor.json").read_text())
    if frozen["kind"] != PRETRUTH_KIND or anchor["kind"] != CHAIN_ANCHOR_KIND:
        raise ValueError("unexpected proof artifact kind")
    if not (digest == metadata["sha256"] == anchor["pretruth_sha256"]
            and anchor["readback"]["data"] == "0x" + digest
            and anchor["readback_matches_pretruth_sha256"] is True
            and saved["readback_matches_pretruth_sha256"] is True):
        raise ValueError("pretruth.json hash differs from commitment evidence")
    if anchor["round_id"] != frozen["round_id"]:
        raise ValueError("anchor round id differs from pretruth.json")
    for key in ("round_id", "timing", "subject", "reference"):
        if frozen[key] != forward[key]:
            raise ValueError(f"{key} differs from pretruth.json")
    for key in ("challenge", "species", "miners"):
        if key in forward and frozen[key] != forward[key]:
            raise ValueError(f"{key} differs from pretruth.json")
    for key in ("network", "netuid", "mechid", "channel", "hotkey"):
        if anchor[key] != saved[key]:
            raise ValueError(f"channel commitment {key} mismatch")

    block = anchor["block_info"]
    proof = anchor["timing_proof"]
    if not (block["number"] == anchor["readback"]["block"] == saved["block"]
            and block["timestamp"] == proof["chain_timestamp"] == saved["chain_timestamp"]):
        raise ValueError("inconsistent inclusion block or timestamp")
    included = parse_time(block["timestamp"])
    for cutoff in ("response_deadline", "holdout_start"):
        if (proof[cutoff] != frozen["timing"][cutoff] or included >= parse_time(proof[cutoff])
                or proof["before_" + cutoff] is not True or saved["before_" + cutoff] is not True):
            raise ValueError(f"commitment not proven before {cutoff}")

    result = anchor.get("submit_result")
    recovered = result is None
    if recovered:
        if recovery is None:
            recovery = json.loads((directory / "chain-recovery.json").read_text())
        if (anchor["status"] != "already_present" or anchor["network"] != "test"
                or recovery != _recovery(anchor, digest, recovery["extrinsic_index"])):
            raise ValueError("recovery does not match the original commitment")
        extrinsic = recovery["extrinsic_id"]
    else:
        if result["success"] is not True or result["block_hash"] != block["hash"]:
            raise ValueError("invalid submission receipt")
        extrinsic = result["extrinsic_id"]
    index = int(extrinsic.split("-")[1])
    if (extrinsic != f"{block['number']}-{index:04d}" or index < 0
            or block["extrinsics"][index] != CALL):
        raise ValueError("invalid commitment extrinsic index")
    if saved.get("extrinsic_id") != extrinsic and not (recovered and saved.get("extrinsic_id") is None):
        raise ValueError("different commitment extrinsics")
    return {**saved, "extrinsic_id": extrinsic, "recovered": recovered}


def verified_commitment(round_dir: str | Path, forward: dict, *, recovery: dict | None = None) -> dict:
    """Validate saved evidence only; the optional chain check independently replays it."""
    try:
        return _verify(Path(round_dir), forward, recovery)
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError(f"incomplete or malformed anchor evidence: {exc}") from exc


async def check(paths: list[Path], client: Any = None, save_recovery: bool = False) -> None:
    for path in paths:
        state = json.loads(path.read_text())
        directory = path.parent
        sidecar = directory / "chain-recovery.json"
        receipt = None
        if client is not None:
            anchor = json.loads((directory / "chain-anchor.json").read_text())
            digest = hashlib.sha256((directory / "pretruth.json").read_bytes()).hexdigest()
            receipt = await read_chain_receipt(client, anchor, digest)
        proof = verified_commitment(directory, state, recovery=receipt if save_recovery else None)
        if receipt and proof["extrinsic_id"] != receipt["extrinsic_id"]:
            raise ValueError("saved extrinsic differs from historical chain call")
        if save_recovery and proof["recovered"] and receipt:
            with sidecar.open("x") as out:
                json.dump(receipt, out, indent=2, sort_keys=True)
                out.write("\n")
        print(state["round_id"], proof["extrinsic_id"], "recovered" if proof["recovered"] else "submitted")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rounds", type=Path, nargs="+", help="paths to round.json")
    parser.add_argument("--check-chain", action="store_true", help="also verify against testnet block data")
    parser.add_argument("--save-recovery", action="store_true", help="recover missing receipts from testnet once")
    args = parser.parse_args()
    if args.check_chain or args.save_recovery:
        if bt is None:
            parser.error("chain checks require requirements-subnet.txt")
        async with bt.Client(network="test") as client:
            await check(args.rounds, client, args.save_recovery)
    else:
        await check(args.rounds)


if __name__ == "__main__":
    asyncio.run(main())
