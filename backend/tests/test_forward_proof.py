import asyncio
import json
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from aeroloop_subnet import forward_round
from aeroloop_subnet.forward_aggregate import aggregate_forward_scores
from aeroloop_subnet.forward_proof import parse_time, read_chain_receipt, verified_commitment


@pytest.fixture()
def recovered(tmp_path):
    source = Path(__file__).resolve().parents[2] / "submission" / "forward-rounds-wave2" / "pm25-sc58553"
    directory = shutil.copytree(source, tmp_path / "round", ignore=shutil.ignore_patterns("score.json"))
    state = forward_round.load_round(directory)
    state["status"] = "responses_collected"
    state.pop("score", None)
    forward_round.save_round(directory, state)
    return directory


def test_recovered_commitment_reaches_aggregate_without_rewriting_receipt(recovered, monkeypatch):
    state = forward_round.load_round(recovered)
    originals = {p: p.read_bytes() for p in recovered.iterdir() if p.name != "round.json"}
    assert state["pretruth"]["bittensor_channel_commitment"]["extrinsic_id"] is None
    assert verified_commitment(recovered, state)["extrinsic_id"] == "8742073-0007"

    async def no_network(_state):
        return [{"timestamp": f"2026-12-27T{hour:02d}:00:00+00:00"} for hour in range(24)]

    # Test proof propagation only: no scoring or truth lookup for an actual wave.
    monkeypatch.setattr(forward_round, "_fetch_holdout_for_state", no_network)
    monkeypatch.setattr(forward_round, "evaluate_round", lambda *_, **__: {
        "miners": [{"miner_id": "fixture", "raw_credit": 1.0}], "integrity_notes": [], "synthetic": True,
        "incentive_version": "aeroloop-incentive/0.3",
    })
    score = forward_round.score_round(recovered, now=parse_time("2026-12-28T00:00:00Z"))
    assert score["forward_round"]["pretruth"]["bittensor_channel_commitment"]["recovered"] is True
    result = aggregate_forward_scores([recovered])
    assert result["rounds"][0]["anchor_extrinsic"] == "8742073-0007"
    assert all(p.read_bytes() == data for p, data in originals.items())
    receipt = recovered / "chain-recovery.json"
    data = json.loads(receipt.read_text())
    data["target"]["channel"] = 14
    receipt.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="recovery"):
        aggregate_forward_scores([recovered])


def test_missing_recovery_and_falsely_early_flags_are_rejected(recovered):
    state = forward_round.load_round(recovered)
    receipt = recovered / "chain-recovery.json"
    receipt.rename(recovered / "unavailable.json")
    with pytest.raises(FileNotFoundError):
        verified_commitment(recovered, state)
    path = recovered / "chain-anchor.json"
    anchor = json.loads(path.read_text())
    late = state["timing"]["response_deadline"]
    anchor["block_info"]["timestamp"] = anchor["timing_proof"]["chain_timestamp"] = late
    state["pretruth"]["bittensor_channel_commitment"]["chain_timestamp"] = late
    path.write_text(json.dumps(anchor))
    with pytest.raises(ValueError, match="response_deadline"):
        verified_commitment(recovered, state)


def test_recovery_requires_exact_call_and_success_at_same_index(recovered):
    anchor = json.loads((recovered / "chain-anchor.json").read_text())
    receipt = json.loads((recovered / "chain-recovery.json").read_text())
    digest = anchor["pretruth_sha256"]
    args = [{"name": k, "value": v} for k, v in receipt["target"].items()]
    call = {"call_module": "Commitments", "call_function": "set_commitment_to", "call_args": args}
    block = SimpleNamespace(
        number=8742073,
        hash=receipt["block_hash"],
        timestamp=parse_time(receipt["chain_timestamp"]),
        extrinsics=[None] * 7 + [{"call": call}],
    )
    events = [
        dict(phase="ApplyExtrinsic", extrinsic_idx=7, module_id=m, event_id=e)
        for m, e in [("Commitments", "Commitment"), ("System", "ExtrinsicSuccess")]
    ]
    record = SimpleNamespace(block=8742073, data="0x" + digest)
    client = SimpleNamespace(
        block_info=AsyncMock(return_value=block),
        query=AsyncMock(return_value=events),
        identity=SimpleNamespace(channel_commitment=AsyncMock(return_value=record)),
    )
    assert asyncio.run(read_chain_receipt(client, anchor, digest)) == receipt
    with pytest.raises(ValueError, match="matching commitment"):
        asyncio.run(read_chain_receipt(client, {**anchor, "channel": 14}, digest))
    events[1]["extrinsic_idx"] = 6
    with pytest.raises(ValueError, match="successful commitment"):
        asyncio.run(read_chain_receipt(client, anchor, digest))
