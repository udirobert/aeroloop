import hashlib
import json
import shutil
from pathlib import Path

from aeroloop_subnet.forward_proof import CHAIN_ANCHOR_KIND, PRETRUTH_KIND
from aeroloop_subnet.forward_round import DEFAULT_VALIDATOR_HOTKEY_SS58
from aeroloop_subnet.subnet_evidence_page import REPO_ROOT as REPO_ROOT_FOR_RENDER, build_page, render_page

TIMING = {
    "response_deadline": "2026-12-25T20:00:00+00:00",
    "holdout_start": "2026-12-26T00:00:00+00:00",
}
IDENTITY = {"network": "test", "netuid": 778, "mechid": 0, "channel": 0, "hotkey": "validator"}
CHAIN_TS = "2026-12-25T17:00:00+00:00"


def write_bundle(root: Path, parent: str, name: str, round_id: str, anchored: bool = True) -> dict:
    round_dir = root / "submission" / parent / name
    round_dir.mkdir(parents=True)
    common = {
        "round_id": round_id,
        "timing": TIMING,
        "subject": {"uid": "sc:1"},
        "reference": {"station": "NLTEST"},
        "species": "PM25",
        "miners": [{"id": "miner-a", "uid": 1}],
    }
    (round_dir / "pretruth.json").write_text(json.dumps({
        "kind": PRETRUTH_KIND,
        **common,
        "collection_completed_at": CHAIN_TS,
        "responses": [{
            "miner_id": "miner-a",
            "latency_ms": 100,
            "status": "response",
            "response": {"model": "test-model", "params": {"scale": 1.1, "bias": 0.2}},
        }],
    }))
    digest = hashlib.sha256((round_dir / "pretruth.json").read_bytes()).hexdigest()
    commitment = {
        **IDENTITY,
        "block": 123,
        "extrinsic_id": "123-0001",
        "chain_timestamp": CHAIN_TS,
        "before_response_deadline": True,
        "before_holdout_start": True,
        "readback_matches_pretruth_sha256": True,
    }
    if anchored:
        (round_dir / "chain-anchor.json").write_text(json.dumps({
            "kind": CHAIN_ANCHOR_KIND,
            "status": "submitted",
            **IDENTITY,
            "round_id": round_id,
            "pretruth_file": "pretruth.json",
            "pretruth_sha256": digest,
            "readback": {"block": 123, "data": "0x" + digest},
            "readback_matches_pretruth_sha256": True,
            "block_info": {
                "number": 123,
                "hash": "0xabc",
                "timestamp": CHAIN_TS,
                "extrinsics": ["Timestamp.set", "Commitments.set_commitment_to"],
            },
            "timing_proof": {
                **TIMING,
                "chain_timestamp": CHAIN_TS,
                "before_response_deadline": True,
                "before_holdout_start": True,
            },
            "submit_result": {"success": True, "block_hash": "0xabc", "extrinsic_id": "123-0001"},
        }))
    (round_dir / "round.json").write_text(json.dumps({
        "kind": "aeroloop-subnet-forward-round-v1",
        "status": "responses_collected",
        **common,
        "pretruth": {
            "sha256": digest,
            "collection_completed_at": CHAIN_TS,
            "bittensor_channel_commitment": commitment,
        },
    }))
    return {"dir": round_dir, "round_id": round_id, "sha256": digest}


def write_aggregate(root, parent, day, bundles, chain=None, reveal=None):
    directory = root / "submission" / parent
    aggregate_path = directory / f"aggregate-{day}.json"
    aggregate = {
        "weights": {"miner-a": 1.0},
        "round_count": len(bundles),
        "rounds": [
            {"round_id": bundle["round_id"], "pretruth_sha256": bundle["sha256"]}
            for bundle in bundles
        ],
    }
    if chain is not None:
        aggregate["chain"] = chain
    aggregate_path.write_text(json.dumps(aggregate))
    if reveal is not None:
        (directory / f"aggregate-{day}-post-reveal.json").write_text(json.dumps(reveal))
    return aggregate_path


def submitted_chain():
    return {
        "netuid": 778,
        "weights_submitted": True,
        "set_weights_result": {"success": True, "extrinsic_id": "900-0001"},
    }


def matching_reveal(commit_extrinsic="900-0001"):
    return {
        "matches_expected_within_0_005": True,
        "chain_weight_row": {"1": 1.0},
        "netuid": 778,
        "network": "test",
        "validator_uid": 0,
        "validator_hotkey": DEFAULT_VALIDATOR_HOTKEY_SS58,
        "commit_extrinsic": commit_extrinsic,
    }


def test_page_renders_both_waves_with_pending_dates(tmp_path):
    write_bundle(tmp_path, "forward-rounds", "round-a", "r1")
    write_bundle(tmp_path, "forward-rounds-wave2", "round-b", "r2")

    html = render_page(tmp_path)

    assert 'id="evidence-index"' in html
    assert "Wave 1 · PM2.5 · holdout 2026-12-26" in html
    assert "Wave 2 · PM2.5 + PM10 · holdout 2026-12-27" in html
    assert "aggregate-2026-12-26.json" in html
    assert "aggregate-2026-12-27.json" in html
    assert "Forward scoring is pending" in html
    assert html.count('class="vr-state ok"') == 2
    assert "commitment evidence missing or failed local verification" not in html
    assert "123-0001" in html
    assert "2 of 2 frozen commitments verified below" in html


def test_local_aggregate_is_not_claimed_as_chain_commitment(tmp_path):
    bundle = write_bundle(tmp_path, "forward-rounds", "round-a", "r1")
    write_aggregate(
        tmp_path, "forward-rounds", "2026-12-26", [bundle],
        chain={"netuid": 778, "weights_submitted": False},
    )

    html = render_page(tmp_path)

    assert "local aggregate only" in html
    assert "weights committed on-chain" not in html


def test_aggregate_with_mismatched_round_entry_is_unverified(tmp_path):
    write_bundle(tmp_path, "forward-rounds", "round-a", "r1")
    write_aggregate(
        tmp_path, "forward-rounds", "2026-12-26",
        [{"round_id": "r1", "sha256": "0" * 64}],
        chain=submitted_chain(),
    )

    html = render_page(tmp_path)

    assert "Aggregate unverified" in html
    assert "weights committed on-chain" not in html
    assert "900-0001" not in html


def test_submitted_aggregate_and_matching_readback(tmp_path):
    bundle = write_bundle(tmp_path, "forward-rounds-wave2", "round-b", "r2")
    reveal = matching_reveal()
    reveal["round_evidence_sha256"] = "placeholder"
    aggregate_path = write_aggregate(
        tmp_path, "forward-rounds-wave2", "2026-12-27", [bundle],
        chain=submitted_chain(), reveal=reveal,
    )
    digest = hashlib.sha256(aggregate_path.read_bytes()).hexdigest()
    reveal_path = aggregate_path.parent / "aggregate-2026-12-27-post-reveal.json"
    reveal = json.loads(reveal_path.read_text())
    reveal["round_evidence_sha256"] = digest
    reveal_path.write_text(json.dumps(reveal))

    html = render_page(tmp_path)

    assert "weights committed on-chain" in html
    assert "post-reveal chain row matches the aggregate" in html
    assert "900-0001" in html


def test_stale_or_mismatched_readback_is_unverified(tmp_path):
    bundle = write_bundle(tmp_path, "forward-rounds-wave2", "round-b", "r2")
    reveal = matching_reveal(commit_extrinsic="999-9999")
    reveal["round_evidence_sha256"] = "0" * 64
    write_aggregate(
        tmp_path, "forward-rounds-wave2", "2026-12-27", [bundle],
        chain=submitted_chain(), reveal=reveal,
    )

    html = render_page(tmp_path)

    assert "post-reveal readback does not match" in html
    assert "post-reveal chain row matches the aggregate" not in html


def test_missing_and_bad_anchor_render_unverified_not_green(tmp_path):
    write_bundle(tmp_path, "forward-rounds", "round-missing", "r1", anchored=False)
    bad = write_bundle(tmp_path, "forward-rounds-wave2", "round-bad", "r2")
    (bad["dir"] / "pretruth.json").write_text('{"tampered": true}')

    html = render_page(tmp_path)

    assert "round-missing" in html
    assert "round-bad" in html
    assert html.count('class="vr-state pending"') == 2
    assert 'class="vr-state ok"' not in html


def test_corrupted_pretruth_and_missing_round_json_render_unverified(tmp_path):
    corrupt = write_bundle(tmp_path, "forward-rounds", "round-corrupt", "r1")
    (corrupt["dir"] / "pretruth.json").write_text("not json {")
    no_state = write_bundle(tmp_path, "forward-rounds-wave2", "round-nostate", "r2")
    (no_state["dir"] / "round.json").unlink()

    html = render_page(tmp_path)

    assert "round-corrupt" in html
    assert "round-nostate" in html
    assert html.count('class="vr-state pending"') == 2
    assert 'class="vr-state ok"' not in html


def test_real_recovered_bundle_gets_verified_recovered_badge(tmp_path):
    source = Path(__file__).resolve().parents[2] / "submission" / "forward-rounds-wave2" / "pm25-sc58553"
    target = tmp_path / "submission" / "forward-rounds-wave2"
    target.mkdir(parents=True)
    copied = shutil.copytree(source, target / "pm25-sc58553")

    html = render_page(tmp_path)

    assert "8742073-0007" in html
    assert "verified · recovered" in html
    assert "chain-recovery.json" in html

    (copied / "pretruth.json").write_text('{"tampered": true}')
    html = render_page(tmp_path)
    assert "8742073-0007" not in html
    assert 'class="vr-state pending"' in html


def test_subnet_evidence_page_writes_output(tmp_path):
    write_bundle(tmp_path, "forward-rounds", "round-a", "r1")
    out = tmp_path / "evidence.html"

    result = build_page(tmp_path, out)

    assert result == out
    html = out.read_text()
    assert "Bittensor testnet · NetUID 778" in html
    assert '/static/aeroloop-system.css' in html
    assert 'class="topbar"' in html
    # consolidated 2027-01-02: subnet page is out of primary nav, so the
    # generated page carries no navlink to itself
    nav = html.split("<nav")[1].split("</nav>")[0]
    assert 'href="/subnet-evidence"' not in nav
    assert 'href="/static/pm10-report.html"' in html
    assert '<h1>Correct the sensor. Prove it before truth exists.' in html
    assert 'Skip to main content' in html
    assert 'id="mechanism"' in html
    assert 'id="week"' in html
    assert 'id="scoreboard"' in html
    assert 'id="verdict"' in html
    assert 'id="join"' in html
    assert 'id="evidence-index"' in html
    assert 'id="cohort-calendar"' in html
    assert 'id="countdown-big"' in html
    assert 'daily-2027-01-05-pm25-sc58553' in html
    assert 'Try the practice rounds' in html


def test_cohort_outcome_embedding(tmp_path):
    """Score artifacts drive the resolution field honestly: scored state only
    when score.json exists; outcome won only when some weight is positive."""
    from aeroloop_subnet.daily_challenges import calendar
    from aeroloop_subnet.subnet_evidence_page import COHORT_ARTIFACTS, cohort_rounds_data

    first = calendar()[0]["rounds"][0]
    second = calendar()[0]["rounds"][1]
    root = tmp_path / "submission" / COHORT_ARTIFACTS

    won = root / first["round_id"]
    won.mkdir(parents=True)
    (won / "round.json").write_text(json.dumps({"status": "frozen"}))
    (won / "score.json").write_text(json.dumps({"weights": {"miner-a": 0.8, "miner-b": 0.0}}))

    lost = root / second["round_id"]
    lost.mkdir(parents=True)
    (lost / "round.json").write_text(json.dumps({"status": "frozen"}))
    (lost / "score.json").write_text(json.dumps({"weights": {"miner-a": 0.0, "miner-b": 0.0}}))

    rounds = {r["id"]: r for r in cohort_rounds_data(tmp_path)}
    assert len(rounds) == 42
    assert rounds[first["round_id"]]["artifact"] == "scored"
    assert rounds[first["round_id"]]["outcome"] == "won"
    assert rounds[second["round_id"]]["artifact"] == "scored"
    assert rounds[second["round_id"]]["outcome"] == "lost"
    # untouched rounds stay honestly unresolved — no artifact, no outcome
    third = calendar()[1]["rounds"][0]
    assert rounds[third["round_id"]]["artifact"] == ""
    assert rounds[third["round_id"]]["outcome"] == ""


def test_cohort_resolution_field_is_wired():
    """The week-as-air field: the medium renders resolution, anchored per day."""
    html = render_page(REPO_ROOT_FOR_RENDER)
    assert 'id="cohort-field"' in html
    assert "__mountCohortField" in html
    assert "anchors" in html
    assert "outcome" in html


def test_cohort_roster_renders_one_operator_one_seat_copy(tmp_path):
    backend = tmp_path / "backend"
    backend.mkdir()
    (backend / "miners-cohort.json").write_text(json.dumps([
        {"id": "miner-b", "operator": "aeroloop-team", "uid": 2, "url": "http://137.66.7.96:8919"},
        {"id": "aulia", "operator": "aulia", "uid": 5, "url": "http://191.222.39.225:8917"},
    ]))

    html = render_page(tmp_path)

    assert "January cohort roster" in html
    assert "One weight-bearing seat per declared operator" in html
    assert "aeroloop-team" in html
    assert "aulia" in html
    assert "miner-a and miner-c" in html
