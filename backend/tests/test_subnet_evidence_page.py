import json
from pathlib import Path

from aeroloop_subnet.subnet_evidence_page import build_page, render_page


def write_round(root: Path, name: str) -> None:
    round_dir = root / "submission" / "forward-rounds" / name
    round_dir.mkdir(parents=True)
    (round_dir / "round.json").write_text(json.dumps({
        "round_id": "round-test",
        "species": "PM25",
        "subject": {"uid": "sc:1"},
        "reference": {"station": "NLTEST"},
    }))
    (round_dir / "pretruth.json").write_text(json.dumps({
        "collection_completed_at": "2026-12-25T17:00:00+00:00",
        "responses": [{
            "miner_id": "miner-a",
            "latency_ms": 100,
            "status": "response",
            "response": {"params": {"scale": 1.1, "bias": 0.2}},
        }],
    }))
    (round_dir / "chain-anchor.json").write_text(json.dumps({
        "pretruth_sha256": "abc123",
        "channel": 0,
        "submit_result": {"extrinsic_id": "123-0001"},
        "timing_proof": {
            "chain_timestamp": "2026-12-25T17:01:00+00:00",
            "before_response_deadline": True,
            "before_holdout_start": True,
        },
    }))


def test_subnet_evidence_page_renders_round_and_pending_aggregate(tmp_path):
    write_round(tmp_path, "round-test")

    html = render_page(tmp_path)

    assert "AeroLoop subnet evidence" in html
    assert "round-test" in html
    assert "123-0001" in html
    assert "abc123" in html
    assert "Forward scoring is pending" in html
    assert "miner-a" in html


def test_subnet_evidence_page_writes_output(tmp_path):
    write_round(tmp_path, "round-test")
    out = tmp_path / "evidence.html"

    result = build_page(tmp_path, out)

    assert result == out
    assert "Bittensor testnet NetUID 778" in out.read_text()


def test_subnet_evidence_page_includes_post_reveal_when_present(tmp_path):
    write_round(tmp_path, "round-test")
    forward = tmp_path / "submission" / "forward-rounds"
    (forward / "aggregate-2026-12-26.json").write_text(json.dumps({
        "weights": {"miner-a": 1.0},
        "chain": {"set_weights_result": {"extrinsic_id": "900-0001"}},
    }))
    (forward / "aggregate-2026-12-26-post-reveal.json").write_text(json.dumps({
        "matches_expected_within_0_005": True,
        "chain_weight_row": {"1": 1.0},
    }))

    html = render_page(tmp_path)

    assert "Forward aggregate complete" in html
    assert "Post-reveal chain readback" in html
    assert "900-0001" in html
    assert "aggregate-2026-12-26-post-reveal.json" in html
