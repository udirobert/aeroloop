"""Discover eligible pilot miners from NetUID 778 testnet axon records.

The operator runs this read-only command to turn `btcli query neurons` output
into a candidate list. Admission is deliberately conservative: only neurons
whose hotkey, UID and axon endpoint exactly match an explicit operator-approved
handoff entry become eligible; every other neuron lands in `review` with a
reason. Nothing here probes the discovered addresses — eligibility for a wave
still needs the signed preflight check and scheduler approval.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

from .forward_round import (
    DEFAULT_VALIDATOR_HOTKEY_SS58,
    _default_btcli_bin,
    _run_btcli_json,
)

NETWORK = "test"
NETUID = 778


def public_endpoint(url: str) -> str:
    """Return the canonical `http://<global IPv4>:<port>` form, or raise.

    Only literal numeric global IPv4 hosts with an explicit port are accepted:
    no domains, credentials, path, query, fragment, or private/reserved/multicast
    addresses, and the input must already match the canonical representation
    byte for byte so nothing ambiguous slips through. Error text never echoes
    the submitted URL.
    """
    try:
        parts = urlsplit(url)
        if parts.scheme != "http" or parts.username or parts.password:
            raise ValueError("non-canonical endpoint")
        if parts.path or parts.query or parts.fragment:
            raise ValueError("non-canonical endpoint")
        if parts.hostname is None or parts.port is None:
            raise ValueError("non-canonical endpoint")
        if not 1 <= parts.port <= 65535:
            raise ValueError("non-canonical endpoint")
        address = ipaddress.IPv4Address(parts.hostname)
    except (TypeError, ValueError) as exc:
        raise ValueError("endpoint must be http://<numeric IPv4>:<port>") from exc
    if not address.is_global or address.is_multicast:
        raise ValueError("endpoint host is not a global IPv4 address")
    canonical = f"http://{address}:{parts.port}"
    if url != canonical:
        raise ValueError("endpoint must match its canonical http://<IPv4>:<port> form exactly")
    return canonical


def _chain_endpoint(axon: Any) -> str:
    """Canonical endpoint from raw chain axon metadata, or raise ValueError."""
    if not isinstance(axon, dict):
        raise ValueError("missing axon metadata")
    ip_type = axon.get("ip_type")
    if ip_type is not None and str(ip_type).lower() not in ("4", "ipv4"):
        raise ValueError("non-IPv4 axon")
    raw_ip, raw_port = axon.get("ip"), axon.get("port")
    if any(type(v) not in (int, str) or not str(v).isascii() or not str(v).isdecimal()
           for v in (raw_ip, raw_port)):
        raise ValueError("undecodable axon metadata")
    address = ipaddress.IPv4Address(int(raw_ip))
    return public_endpoint(f"http://{address}:{int(raw_port)}")


def _neuron_row(neuron: Any) -> Dict[str, Any]:
    if not isinstance(neuron, dict):
        raise ValueError("malformed neuron record")
    uid = neuron.get("uid")
    hotkey = neuron.get("hotkey")
    if isinstance(uid, bool) or not isinstance(uid, int) or not 0 <= uid <= 65535:
        raise ValueError("malformed neuron uid")
    if not isinstance(hotkey, str) or not hotkey.strip():
        raise ValueError("malformed neuron hotkey")
    return {"uid": uid, "hotkey": hotkey.strip()}


def load_miner_config_list(miners: Any) -> List[Dict[str, Any]]:
    """Validate an approved handoff list: {id, uid, hotkey, url, operator?}."""
    if not isinstance(miners, list):
        raise ValueError("approved list must be a JSON list")
    seen_ids = set()
    seen_hotkeys = set()
    seen_operators = set()
    for entry in miners:
        if not isinstance(entry, dict):
            raise ValueError("each approved entry must be an object")
        missing = {"id", "uid", "hotkey", "url"} - set(entry)
        if missing:
            raise ValueError(f"approved entry missing fields: {sorted(missing)}")
        if (isinstance(entry["uid"], bool) or not isinstance(entry["uid"], int)
                or not 0 <= entry["uid"] <= 65535
                or not isinstance(entry["id"], str) or not entry["id"].strip()
                or not isinstance(entry["hotkey"], str) or not entry["hotkey"].strip()
                or not isinstance(entry["url"], str) or not entry["url"].strip()):
            raise ValueError("approved entry has malformed id, uid, hotkey or url")
        if entry["id"] in seen_ids:
            raise ValueError(f"duplicate approved id {entry['id']}")
        if entry["hotkey"] in seen_hotkeys:
            raise ValueError(f"duplicate approved hotkey {entry['hotkey']}")
        operator = entry.get("operator")
        if operator is not None:
            if not isinstance(operator, str) or not operator.strip():
                raise ValueError("approved operator must be a non-empty string when present")
            operator = operator.strip()
            if operator in seen_operators:
                raise ValueError(f"duplicate approved operator {operator}")
            seen_operators.add(operator)
            entry["operator"] = operator
        seen_ids.add(entry["id"])
        seen_hotkeys.add(entry["hotkey"])
    return miners


def discover(neurons: List[Dict[str, Any]], approved: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Classify chain neurons into eligible / review / errors.

    `approved` is the operator-reviewed handoff list ({id, uid, hotkey, url}
    entries). Only exact matches on uid, hotkey and canonical endpoint are
    eligible; everything else is review-only, never auto-approved. Duplicates
    are detected across ALL records on each key, so no first-match record can
    slip through: if a uid, hotkey or endpoint appears twice, every record
    carrying it is held for review.
    """
    errors: List[str] = []
    review: List[Dict[str, Any]] = []
    eligible: List[Dict[str, Any]] = []
    candidates: List[Dict[str, Any]] = []
    valid: Dict[int, Dict[str, Any]] = {}

    for neuron in neurons:
        try:
            row = _neuron_row(neuron)
        except ValueError as exc:
            review.append({"uid": None, "hotkey": None, "reason": f"malformed neuron: {exc}"})
            continue
        if row["uid"] == 0 or row["hotkey"] == DEFAULT_VALIDATOR_HOTKEY_SS58:
            review.append({**row, "reason": "validator identity"})
            continue
        raw = neuron.get("raw")
        try:
            row["endpoint"] = _chain_endpoint(
                raw.get("axon_info") if isinstance(raw, dict) else None)
        except ValueError as exc:
            row["reason"] = f"invalid axon: {exc}"
        candidates.append(row)

    counts = {
        key: Counter(row[key] for row in candidates if key in row)
        for key in ("uid", "hotkey", "endpoint")
    }
    for row in candidates:
        if "reason" in row:
            review.append(row)
        elif any(counts[key][row[key]] > 1 for key in counts):
            review.append({**row, "reason": "duplicate uid, hotkey or endpoint"})
        else:
            valid[row["uid"]] = row

    try:
        approved = load_miner_config_list(approved)
    except ValueError as exc:
        errors.append(f"approved handoff invalid: {exc}")
        approved = []

    seen_approved_uids = set()
    for entry in approved:
        miner_id = entry["id"]
        uid = entry["uid"]
        hotkey = entry["hotkey"]
        url = entry["url"]
        if uid in seen_approved_uids:
            errors.append(f"{miner_id}: duplicate approved uid {uid}")
            continue
        seen_approved_uids.add(uid)
        neuron = valid.get(uid)
        if neuron is None:
            errors.append(f"{miner_id}: no valid chain neuron for approved uid {uid}")
            continue
        try:
            canonical_url = public_endpoint(url)
        except ValueError as exc:
            errors.append(f"{miner_id}: approved url invalid: {exc}")
            continue
        if hotkey != neuron["hotkey"]:
            errors.append(f"{miner_id}: approved hotkey does not match chain uid {uid}")
            continue
        if canonical_url != neuron["endpoint"]:
            errors.append(f"{miner_id}: approved url does not match chain axon {neuron['endpoint']}")
            continue
        row = {"id": miner_id, "uid": uid, "hotkey": hotkey, "url": canonical_url}
        if entry.get("operator"):
            row["operator"] = entry["operator"]
        eligible.append(row)
        del valid[uid]

    for row in valid.values():
        review.append({**row, "reason": "unknown neuron; needs explicit approval"})

    if errors:
        eligible = []
    eligible.sort(key=lambda row: row["uid"])
    return {
        "network": NETWORK,
        "netuid": NETUID,
        "eligible": eligible,
        "review": review,
        "errors": errors,
    }


def _load_json_file(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot load {path}: {exc}") from exc


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved", help="operator-approved handoff list JSON")
    parser.add_argument("--neurons", help="offline `btcli query neurons` JSON list")
    parser.add_argument("--out", help="write ready-to-use miner config (new file only)")
    args = parser.parse_args(argv)

    try:
        if args.neurons:
            neurons = _load_json_file(args.neurons)
        else:
            binary = _default_btcli_bin()
            if not binary:
                raise ValueError("btcli is unavailable")
            neurons = _run_btcli_json([
                binary, "--network", "test", "--json",
                "query", "neurons", "--netuid", "778",
            ])
        if not isinstance(neurons, list):
            raise ValueError("neurons input must be a JSON list")
        approved = _load_json_file(args.approved) if args.approved else []
        result = discover(neurons, approved)
    except (ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1

    all_matched = bool(result["eligible"]) and len(result["eligible"]) == len(approved or [])
    if args.out:
        if not approved:
            result["errors"].append("--out requires an --approved handoff file")
        elif not result["errors"] and all_matched:
            try:
                with open(args.out, "x") as handle:
                    json.dump(result["eligible"], handle, indent=2)
                    handle.write("\n")
            except OSError as exc:
                result["errors"].append(f"cannot write {args.out}: {exc}")
        elif not result["errors"]:
            result["errors"].append("not all approved miners matched; refusing to write partial config")

    print(json.dumps({"status": "error" if result["errors"] else "ok", **result}, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
