"""Thin chain boundary for the Bittensor-specific operations."""
from __future__ import annotations

from typing import Any, Dict, Mapping, Optional


def weights_by_uid(evidence: Dict[str, Any], uid_by_miner: Mapping[str, int]) -> Dict[int, float]:
    """Map evidence-bundle miner IDs onto chain UIDs for `SetWeights`."""
    missing = sorted(set(evidence.get("weights", {})) - set(uid_by_miner))
    if missing:
        raise ValueError(f"missing UID mapping for miners: {', '.join(missing)}")
    return {
        int(uid_by_miner[miner_id]): float(weight)
        for miner_id, weight in evidence.get("weights", {}).items()
    }


def set_weights_from_evidence(
    evidence: Dict[str, Any],
    uid_by_miner: Mapping[str, int],
    netuid: int,
    wallet: str,
    hotkey: Optional[str] = None,
    network: str = "test",
) -> Any:
    """Submit normalized evidence weights through the current Bittensor SDK.

    This function is deliberately thin: key custody, prompts, dry-run/policy
    decisions, and transaction evidence handling stay at the operator boundary.
    """
    import bittensor as bt

    return bt.set_weights(
        netuid,
        weights_by_uid(evidence, uid_by_miner),
        wallet=wallet,
        hotkey=hotkey,
        network=network,
    )
