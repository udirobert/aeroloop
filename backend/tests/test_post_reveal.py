import json

from aeroloop_subnet import post_reveal


def write_evidence(tmp_path, weights=None, extrinsic="900-0001"):
    path = tmp_path / "aggregate.json"
    path.write_text(json.dumps({
        "chain": {
            "uid_weights": weights or {"1": 0.6, "2": 0.4},
            "set_weights_result": {"extrinsic_id": extrinsic},
        }
    }) + "\n")
    return path


def test_capture_post_reveal_matches_quantized_chain_row(tmp_path, monkeypatch):
    evidence = write_evidence(tmp_path)
    monkeypatch.setattr(post_reveal, "query_timelocked_commits", lambda network, netuid: {})
    monkeypatch.setattr(post_reveal, "query_weights", lambda network, netuid: {"0": {"1": 0.600001, "2": 0.399999}})

    artifact = post_reveal.capture_post_reveal(evidence, netuid=778)

    assert artifact["kind"] == post_reveal.POST_REVEAL_KIND
    assert artifact["matches_expected_within_0_005"] is True
    assert artifact["commit_extrinsic"] == "900-0001"
    assert artifact["commit_block"] == 900
    assert artifact["chain_weight_row"] == {"1": 0.600001, "2": 0.399999}


def test_capture_post_reveal_records_pending_metadata_and_mismatch(tmp_path, monkeypatch):
    evidence = write_evidence(tmp_path)
    pending = {
        "round": [{
            "hotkey": post_reveal.DEFAULT_VALIDATOR_HOTKEY,
            "commit_block": 900,
            "reveal_round": 123,
            "reveals_at": "2026-12-26T02:00:00+00:00",
        }]
    }
    monkeypatch.setattr(post_reveal, "query_timelocked_commits", lambda network, netuid: pending)
    monkeypatch.setattr(post_reveal, "query_weights", lambda network, netuid: {"0": {"1": 0.5, "2": 0.5}})

    artifact = post_reveal.capture_post_reveal(evidence, netuid=778, wait=False)

    assert artifact["matches_expected_within_0_005"] is False
    assert artifact["commit_metadata_before_reveal"]["reveal_round"] == 123
    assert artifact["scheduled_reveal_at"] == "2026-12-26T02:00:00+00:00"
