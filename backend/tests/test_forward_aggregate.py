import hashlib
import json

import pytest

from aeroloop_subnet.forward_aggregate import aggregate_forward_scores


def write_score(root, name, round_id, miner_rows, anchor=True):
    round_dir = root / name
    round_dir.mkdir()
    pretruth = round_dir / "pretruth.json"
    pretruth.write_text(json.dumps({"round_id": round_id, "frozen": True}) + "\n")
    digest = hashlib.sha256(pretruth.read_bytes()).hexdigest()
    commitment = {
        "extrinsic_id": "123-0001",
        "before_response_deadline": True,
        "before_holdout_start": True,
        "chain_timestamp": "2026-12-25T17:00:00+00:00",
    }
    anchor_doc = {
        "kind": "aeroloop-forward-round-bittensor-channel-commitment-v1",
        "pretruth_sha256": digest,
        "readback_matches_pretruth_sha256": anchor,
        "readback": {"data": "0x" + digest},
        "timing_proof": {
            "before_response_deadline": anchor,
            "before_holdout_start": anchor,
        },
        "submit_result": {"extrinsic_id": "123-0001"} if anchor else {},
    }
    (round_dir / "chain-anchor.json").write_text(json.dumps(anchor_doc) + "\n")
    evidence = {
        "kind": "aeroloop-subnet-round-evidence",
        "synthetic": False,
        "forward_round": {
            "round_id": round_id,
            "subject": {"uid": "sc:1"},
            "reference": {"station": "NLTEST"},
            "timing": {"holdout_start": "2026-12-26T00:00:00+00:00"},
            "commit_before_truth": True,
            "pretruth": {
                "sha256": digest,
                "bittensor_channel_commitment": commitment if anchor else {},
            },
        },
        "miners": miner_rows,
        "weights": {},
    }
    (round_dir / "score.json").write_text(json.dumps(evidence) + "\n")
    return round_dir


def miner_row(miner_id, raw_credit, status="scored"):
    return {"miner_id": miner_id, "raw_credit": raw_credit, "status": status}


def test_forward_aggregate_gives_each_round_equal_influence(tmp_path):
    round1 = write_score(tmp_path, "round1", "r1", [
        miner_row("miner-a", 9.0),
        miner_row("miner-b", 3.0),
    ])
    round2 = write_score(tmp_path, "round2", "r2", [
        miner_row("miner-a", 1.0),
        miner_row("miner-b", 1.0),
    ])

    evidence = aggregate_forward_scores([round1, round2])

    assert evidence["kind"] == "aeroloop-subnet-forward-aggregate-v1"
    assert evidence["round_count"] == 2
    assert evidence["weights"] == {"miner-a": 0.625, "miner-b": 0.375}
    rows = {row["miner_id"]: row for row in evidence["miners"]}
    assert rows["miner-a"]["round_shares"] == {"r1": 0.75, "r2": 0.5}
    assert rows["miner-b"]["round_shares"] == {"r1": 0.25, "r2": 0.5}
    assert rows["miner-a"]["positive_round_fraction"] == 1.0


def test_forward_aggregate_treats_missing_miner_as_zero_for_that_round(tmp_path):
    round1 = write_score(tmp_path, "round1", "r1", [
        miner_row("miner-a", 1.0),
        miner_row("miner-b", 1.0),
    ])
    round2 = write_score(tmp_path, "round2", "r2", [
        miner_row("miner-b", 1.0),
    ])

    evidence = aggregate_forward_scores([round1, round2])
    rows = {row["miner_id"]: row for row in evidence["miners"]}

    assert rows["miner-a"]["round_shares"] == {"r1": 0.5, "r2": 0.0}
    assert rows["miner-a"]["round_statuses"]["r2"] == "missing"
    assert rows["miner-a"]["positive_rounds"] == 1
    assert evidence["weights"] == {"miner-a": 0.25, "miner-b": 0.75}


def test_forward_aggregate_refuses_round_without_before_truth_anchor(tmp_path):
    round1 = write_score(tmp_path, "round1", "r1", [miner_row("miner-a", 1.0)], anchor=False)

    with pytest.raises(ValueError, match="missing Bittensor channel-commitment"):
        aggregate_forward_scores([round1])
