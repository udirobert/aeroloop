"""Capture post-reveal validator weight rows for submitted subnet evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from .forward_round import _default_btcli_bin, _run_btcli_json, parse_time
from .validator_runner import write_evidence

POST_REVEAL_KIND = "aeroloop-subnet-post-reveal-weight-readback"
DEFAULT_VALIDATOR_HOTKEY = "5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT"


def _query(network: str, netuid: int, subject: str) -> Any:
    binary = _default_btcli_bin()
    if not binary:
        raise ValueError("btcli is unavailable; install the subnet environment or set BTCLI_BIN")
    return _run_btcli_json([
        binary,
        "--network",
        network,
        "--json",
        "query",
        subject,
        "--netuid",
        str(netuid),
    ])


def query_weights(network: str, netuid: int) -> Dict[str, Any]:
    document = _query(network, netuid, "weights")
    if not isinstance(document, dict):
        raise RuntimeError("btcli query weights did not return an object")
    return document


def query_timelocked_commits(network: str, netuid: int) -> Any:
    return _query(network, netuid, "timelocked-weight-commits")


def _walk_documents(value: Any) -> Iterable[Dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk_documents(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_documents(child)


def find_pending_commit(document: Any, hotkey: str, commit_block: Optional[int] = None) -> Optional[Dict[str, Any]]:
    candidates = []
    for row in _walk_documents(document):
        if row.get("hotkey") != hotkey:
            continue
        if "reveal_round" not in row and "commit_block" not in row:
            continue
        row_block = row.get("commit_block")
        if commit_block is not None and row_block not in (None, commit_block, str(commit_block)):
            continue
        candidates.append(row)
    if not candidates:
        return None
    return max(candidates, key=lambda row: int(row.get("commit_block") or 0))


def _normalized_weights(value: Dict[str, Any]) -> Dict[str, float]:
    return {str(key): float(weight) for key, weight in (value or {}).items()}


def _load_evidence(path: Path) -> Dict[str, Any]:
    document = json.loads(path.read_text())
    if not isinstance(document, dict):
        raise ValueError(f"expected JSON object in {path}")
    return document


def _expected_from_evidence(evidence: Dict[str, Any]) -> Dict[str, float]:
    chain = evidence.get("chain") or {}
    uid_weights = chain.get("uid_weights")
    if not uid_weights:
        raise ValueError("evidence does not contain chain.uid_weights")
    return _normalized_weights(uid_weights)


def _extrinsic_from_evidence(evidence: Dict[str, Any]) -> Optional[str]:
    return ((evidence.get("chain") or {}).get("set_weights_result") or {}).get("extrinsic_id")


def _compare(row: Dict[str, float], expected: Dict[str, float]) -> Dict[str, float]:
    return {
        uid: row.get(uid, 0.0) - expected_weight
        for uid, expected_weight in sorted(expected.items())
    }


def capture_post_reveal(
    evidence_path: str | Path,
    *,
    netuid: int,
    network: str = "test",
    validator_hotkey: str = DEFAULT_VALIDATOR_HOTKEY,
    validator_uid: int = 0,
    wait: bool = False,
    timeout_minutes: float = 360.0,
    poll_seconds: float = 60.0,
    tolerance: float = 0.005,
) -> Dict[str, Any]:
    evidence_path = Path(evidence_path)
    evidence = _load_evidence(evidence_path)
    expected = _expected_from_evidence(evidence)
    extrinsic = _extrinsic_from_evidence(evidence)
    commit_block = int(extrinsic.split("-", 1)[0]) if extrinsic and extrinsic.split("-", 1)[0].isdigit() else None

    pending_document = query_timelocked_commits(network, netuid)
    pending = find_pending_commit(pending_document, validator_hotkey, commit_block)
    started = datetime.now(timezone.utc)
    deadline = started + timedelta(minutes=timeout_minutes)

    while True:
        weights_document = query_weights(network, netuid)
        row = _normalized_weights(weights_document.get(str(validator_uid)) or {})
        delta = _compare(row, expected)
        matches = bool(row) and all(abs(value) <= tolerance for value in delta.values())
        if matches or not wait or datetime.now(timezone.utc) >= deadline:
            break
        time.sleep(max(0.0, poll_seconds))

    artifact: Dict[str, Any] = {
        "kind": POST_REVEAL_KIND,
        "netuid": netuid,
        "network": network,
        "validator_uid": validator_uid,
        "validator_hotkey": validator_hotkey,
        "commit_extrinsic": extrinsic,
        "commit_block": commit_block,
        "commit_metadata_before_reveal": pending,
        "round_evidence_file": str(evidence_path),
        "round_evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "expected_uid_weights": expected,
        "chain_weight_row": row,
        "quantization_delta": delta,
        "matches_expected_within_0_005": matches,
        "tolerance": tolerance,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "waited_for_reveal": wait,
        "note": (
            "btcli normalizes max-upscaled u16 chain rows to fractions; small deltas are chain "
            "quantization/normalization, not scoring changes."
        ),
    }
    if pending and pending.get("reveals_at"):
        artifact["scheduled_reveal_at"] = pending["reveals_at"]
        try:
            artifact["reveal_time_was_future_when_first_observed"] = parse_time(pending["reveals_at"]) > started
        except ValueError:
            pass
    return artifact


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", required=True, help="submitted round/aggregate evidence JSON")
    parser.add_argument("--out", required=True)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--network", default="test")
    parser.add_argument("--validator-hotkey", default=DEFAULT_VALIDATOR_HOTKEY)
    parser.add_argument("--validator-uid", type=int, default=0)
    parser.add_argument("--wait", action="store_true")
    parser.add_argument("--timeout-minutes", type=float, default=360.0)
    parser.add_argument("--poll-seconds", type=float, default=60.0)
    args = parser.parse_args()

    artifact = capture_post_reveal(
        args.evidence,
        netuid=args.netuid,
        network=args.network,
        validator_hotkey=args.validator_hotkey,
        validator_uid=args.validator_uid,
        wait=args.wait,
        timeout_minutes=args.timeout_minutes,
        poll_seconds=args.poll_seconds,
    )
    write_evidence(artifact, args.out)
    print(json.dumps({
        "status": "ok" if artifact["matches_expected_within_0_005"] else "weight_row_not_matching_yet",
        "out": args.out,
        "matches": artifact["matches_expected_within_0_005"],
        "chain_weight_row": artifact["chain_weight_row"],
    }, indent=2, sort_keys=True))
    if not artifact["matches_expected_within_0_005"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
