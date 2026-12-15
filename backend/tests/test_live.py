import hashlib
import json
from datetime import datetime, timezone

import commitments
import db
import live
from conftest import make_pairs


def _commit(pairs):
    return live.commit_proposals(pairs, proposers=[])


def test_commit_hashes_payload(temp_db):
    pairs = make_pairs(12)
    out = _commit(pairs)
    assert out["status"] == "committed"
    assert out["tune_cutoff"] == pairs[-1]["timestamp"]
    rec = out["committed"][0]
    assert rec["proposer"] == "heuristic"
    assert rec["status"] == "pending_future_truth"
    assert rec["commit_hash"] == hashlib.sha256(
        rec["commit_payload"].encode("utf-8")).hexdigest()
    payload = json.loads(rec["commit_payload"])
    assert payload["kind"] == "live-proposal"
    assert payload["tune_n"] == 12
    assert payload["params"]["bias"] is not None


def test_commit_requires_minimum_pairs(temp_db):
    out = _commit(make_pairs(3))
    assert out["status"] == "insufficient_data"


def test_resolve_pending_then_scored(temp_db):
    all_pairs = make_pairs(24)
    cid = _commit(all_pairs[:12])["committed"][0]["id"]

    pending = live.resolve(cid, all_pairs[:12])
    assert pending["status"] == "pending_future_truth"

    gated = []

    def gate(text):
        gated.append(text)
        return {"status": "accept", "reppo": {"id": "r1"}}

    got = live.resolve(cid, all_pairs, gate=gate)
    assert got["status"] == "scored"
    res = got["resolution"]
    assert res["n_future"] == 12
    assert "no auto-adoption" in res["note"]
    assert res["proposal"]["n"] == 12
    assert res["incumbent"]["n"] == 12
    assert res["improved_on_future"] is True   # actual has a steady +1.5 bias
    assert res["adoptable"] is True
    assert gated and "PROPOSAL ID:" in gated[0]

    row = db.get_live_commitment(cid)
    assert row["status"] == "scored"
    assert row["resolution"]["n_future"] == 12

    again = live.resolve(cid, all_pairs)
    assert again["status"] == "already_resolved"


def test_failed_proposer_recorded_without_hash(temp_db):
    out = live.commit_proposals(
        make_pairs(12), proposers=[{"name": "broken", "enabled": True}])
    rec = next(r for r in out["committed"] if r["proposer"] == "broken")
    assert rec["commit_hash"] is None
    assert rec["status"] == "failed"
    assert "missing" in rec["error"]
    assert live.resolve(rec["id"], make_pairs(12))["status"] == "failed_attempt"


def test_live_commitment_enters_merkle_batch(temp_db, monkeypatch, tmp_path):
    anchors = tmp_path / "anchors"
    monkeypatch.setenv("ANCHORS_DIR", str(anchors))
    cid = _commit(make_pairs(12))["committed"][0]["id"]

    day = datetime.now(timezone.utc).date().isoformat()
    built = commitments.build_batch(day, force=True)
    assert built["status"] == "built"
    assert built["n_leaves"] == 1

    record = json.loads((anchors / f"{day}.json").read_text())
    assert record["leaves"][0]["live_commitment_id"] == cid
    assert "prediction_id" not in record["leaves"][0]

    view = commitments.live_commitment(cid)
    assert view["kind"] == "live-proposal"
    assert view["hash_matches"] is True
    assert view["anchor"]["proof_valid"] is True
    assert view["anchor"]["roots_consistent"] is True

    # second batch for the same day must not re-anchor the same leaf
    again = commitments.build_batch(day, force=True)
    assert again["status"] == "exists"
