"""Batch cohort activation: ordering, pins, deadlines, partial failure."""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

import aeroloop_subnet.cohort as cohort
from aeroloop_subnet.daily_challenges import calendar
from aeroloop_subnet.scheduled_wave import load_plan
from aeroloop_subnet.validator import INCENTIVE_V05

FIRST_DEADLINE = min(spec["response_deadline"] for wave in calendar() for spec in wave["rounds"])


def _write_anchor(round_dir, status="submitted"):
    digest = hashlib.sha256((round_dir / "pretruth.json").read_bytes()).hexdigest()
    (round_dir / "chain-anchor.json").write_text(json.dumps({
        "status": status,
        "pretruth_sha256": digest,
        "readback_matches_pretruth_sha256": True,
    }))
    return {"status": status}


def _fakes(monkeypatch, anchor_fail_at=None):
    def fake_open(round_dir, **spec):
        round_dir.mkdir(parents=True)
        (round_dir / "round.json").write_text(json.dumps({"round_id": spec["round_id"], "status": "open"}))
        return {"round_id": spec["round_id"]}

    def fake_collect(round_dir, miners, **kwargs):
        assert kwargs["verify_chain_axons"] is True
        assert kwargs["use_ots"] is True
        assert kwargs["netuid"] == 778
        content = json.dumps({"responses": ["frozen"], "round": round_dir.name})
        (round_dir / "pretruth.json").write_text(content)
        (round_dir / "pretruth.json.ots").write_text("ots-pending")
        return {"status": "responses_collected"}

    def fake_anchor(round_dir, **kwargs):
        if anchor_fail_at is not None and round_dir.name == anchor_fail_at:
            raise RuntimeError("chain submission failed")
        assert kwargs["submit"] is True
        return _write_anchor(round_dir)

    monkeypatch.setattr(cohort, "open_round", _asyncwrap(fake_open))
    monkeypatch.setattr(cohort, "collect_responses", fake_collect)
    monkeypatch.setattr(cohort, "anchor_pretruth_to_channel", fake_anchor)
    monkeypatch.setattr(cohort, "_build_header_factories", lambda *a: {"fake": object()})


def _asyncwrap(fn):
    async def wrapper(*args, **kwargs):
        return fn(*args, **kwargs)
    return wrapper


def _run(tmp_path, monkeypatch, **kwargs):
    miners = tmp_path / "miners.json"
    miners.write_text(json.dumps([{"id": "m1", "url": "http://x", "uid": 1, "hotkey": "hk", "operator": "op1"}]))
    return cohort.activate(
        root=tmp_path / "cohort",
        plan_path=tmp_path / "plan.json",
        miners_path=miners,
        **kwargs,
    )


def test_preview_is_side_effect_free_and_complete():
    result = cohort.preview(datetime(2027, 1, 3, tzinfo=timezone.utc))
    assert result["round_count"] == 42
    assert result["expired_rounds"] == 0
    assert result["incentive_version"] == INCENTIVE_V05
    assert result["channels"] == "20..61"
    assert len(result["waves"]) == 7
    assert all(len(wave["rounds"]) == 6 for wave in result["waves"])


def test_activate_batches_all_rounds_and_writes_valid_plan(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    result = _run(tmp_path, monkeypatch)

    assert result["status"] == "activated"
    assert result["completed_rounds"] == 42
    assert not result["errors"] and not result["expired_rounds"]

    plan_path = tmp_path / "plan.json"
    waves = load_plan(plan_path)
    assert len(waves) == 7
    assert sum(len(wave["rounds"]) for wave in waves) == 42
    for wave in waves:
        assert wave["incentive_version"] == INCENTIVE_V05
        assert wave["miners"] == "miners-cohort.json"
        for name, pin in wave["rounds"].items():
            round_dir = tmp_path / "cohort" / name
            assert pin == hashlib.sha256((round_dir / "pretruth.json").read_bytes()).hexdigest()
            for required in ("round.json", "pretruth.json", "pretruth.json.ots", "chain-anchor.json"):
                assert (round_dir / required).is_file()
    assert (tmp_path / "cohort" / "miners-cohort.json").is_file()


def test_activate_processes_rounds_in_deadline_order(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    opened = []
    original_open = cohort.open_round

    async def tracking_open(round_dir, **spec):
        opened.append(spec["round_id"])
        return await original_open(round_dir, **spec)

    monkeypatch.setattr(cohort, "open_round", tracking_open)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    result = _run(tmp_path, monkeypatch)
    assert result["status"] == "activated"
    assert len(opened) == 42
    assert opened[0].startswith("daily-2027-01-05")
    assert opened[-1].startswith("daily-2027-01-11")


def test_activate_refuses_existing_evidence(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    root = tmp_path / "cohort"
    root.mkdir()
    (root / "stray").write_text("x")
    with pytest.raises(ValueError, match="not empty"):
        _run(tmp_path, monkeypatch)

    import shutil
    shutil.rmtree(root)
    plan = tmp_path / "plan.json"
    plan.write_text("[]")
    with pytest.raises(ValueError, match="plan already exists"):
        _run(tmp_path, monkeypatch)


def test_activate_finalizes_partial_plan_when_deadlines_expire(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    # Clock starts before the first deadline but jumps past all deadlines
    # after the first day completes, so later rounds are never attempted.
    ticks = {"n": 0}

    def advancing():
        ticks["n"] += 1
        if ticks["n"] <= 6:
            return FIRST_DEADLINE - timedelta(hours=2)
        return FIRST_DEADLINE + timedelta(days=10)

    monkeypatch.setattr(cohort, "utcnow", advancing)
    result = _run(tmp_path, monkeypatch)

    assert result["status"] == "error"
    assert result["completed_rounds"] == 6
    assert len(result["expired_rounds"]) == 36
    waves = load_plan(tmp_path / "plan.json")
    assert len(waves) == 1
    assert waves[0]["holdout_day"] == "2027-01-05"


def test_activate_stops_on_anchor_failure_and_reports(tmp_path, monkeypatch):
    day1 = [spec["round_id"] for wave in calendar() for spec in wave["rounds"]
            if spec["response_deadline"] == FIRST_DEADLINE]
    failing_round = day1[3]  # fourth processed: stable deadline ordering keeps calendar order
    _fakes(monkeypatch, anchor_fail_at=failing_round)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    result = _run(tmp_path, monkeypatch)

    assert result["status"] == "error"
    assert result["errors"] == [{"round_id": failing_round, "error": "chain submission failed"}]
    assert result["completed_rounds"] == 3
    assert "batch stopped early" in result["note"]


def test_resume_completes_interrupted_batch_with_unchanged_pins(tmp_path, monkeypatch):
    day1 = [spec["round_id"] for wave in calendar() for spec in wave["rounds"]
            if spec["response_deadline"] == FIRST_DEADLINE]
    failing_round = day1[3]
    _fakes(monkeypatch, anchor_fail_at=failing_round)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    first = _run(tmp_path, monkeypatch)
    assert first["status"] == "error"
    assert first["completed_rounds"] == 3
    original_plan = json.loads((tmp_path / "plan.json").read_text())
    original_pins = {rid: pin for wave in original_plan for rid, pin in wave["rounds"].items()}

    # Second operator session: the transient chain failure is gone.
    _fakes(monkeypatch, anchor_fail_at=None)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    miners = tmp_path / "miners.json"
    second = cohort.activate(
        root=tmp_path / "cohort", plan_path=tmp_path / "plan.json",
        miners_path=miners, resume=True,
    )
    assert second["status"] == "activated"
    assert second["completed_rounds"] == 42
    assert second["resumed_rounds_skipped"] == 3

    waves = load_plan(tmp_path / "plan.json")
    assert len(waves) == 7
    new_pins = {rid: pin for wave in waves for rid, pin in wave["rounds"].items()}
    for rid, pin in original_pins.items():
        assert new_pins[rid] == pin  # pins from the first batch are immutable


def test_resume_skips_completed_without_network_or_chain_work(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    first = _run(tmp_path, monkeypatch)
    assert first["status"] == "activated"

    calls = {"open": 0, "collect": 0, "anchor": 0}

    async def counting_open(round_dir, **spec):
        calls["open"] += 1
        raise AssertionError("open_round must not run for completed rounds")

    def counting_collect(*a, **k):
        calls["collect"] += 1
        raise AssertionError("collect_responses must not run for completed rounds")

    def counting_anchor(*a, **k):
        calls["anchor"] += 1
        raise AssertionError("anchor must not run for completed rounds")

    monkeypatch.setattr(cohort, "open_round", counting_open)
    monkeypatch.setattr(cohort, "collect_responses", counting_collect)
    monkeypatch.setattr(cohort, "anchor_pretruth_to_channel", counting_anchor)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    miners = tmp_path / "miners.json"
    second = cohort.activate(
        root=tmp_path / "cohort", plan_path=tmp_path / "plan.json",
        miners_path=miners, resume=True,
    )
    assert second["status"] == "activated"
    assert second["completed_rounds"] == 42
    assert second["resumed_rounds_skipped"] == 42
    assert calls == {"open": 0, "collect": 0, "anchor": 0}


def test_resume_picks_up_half_finished_rounds_at_the_right_step(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    miners = tmp_path / "miners.json"
    miners.write_text(json.dumps([{"id": "m1", "url": "http://x", "uid": 1, "hotkey": "hk", "operator": "op1"}]))
    root = tmp_path / "cohort"
    root.mkdir()

    specs = [spec for wave in calendar() for spec in wave["rounds"]]
    specs.sort(key=lambda s: s["response_deadline"])
    open_only, collected_only = specs[0], specs[1]

    # Round 1 stopped right after open_round; round 2 after collection.
    for spec, with_pretruth in ((open_only, False), (collected_only, True)):
        rd = root / spec["round_id"]
        rd.mkdir()
        (rd / "round.json").write_text(json.dumps({"round_id": spec["round_id"], "status": "open"}))
        if with_pretruth:
            (rd / "pretruth.json").write_text(json.dumps({"responses": ["frozen"]}))
            (rd / "pretruth.json.ots").write_text("ots-pending")

    steps = {"open": [], "collect": [], "anchor": []}

    async def tracking_open(round_dir, **spec):
        steps["open"].append(round_dir.name)
        round_dir.mkdir(parents=True, exist_ok=True)
        (round_dir / "round.json").write_text(json.dumps({"round_id": spec["round_id"], "status": "open"}))
        return {"round_id": spec["round_id"]}

    def tracking_collect(round_dir, miners, **kwargs):
        steps["collect"].append(round_dir.name)
        assert not (round_dir / "pretruth.json").exists(), "collect must not re-run on frozen responses"
        (round_dir / "pretruth.json").write_text(json.dumps({"responses": ["frozen"]}))
        (round_dir / "pretruth.json.ots").write_text("ots-pending")
        return {"status": "responses_collected"}

    def tracking_anchor(round_dir, **kwargs):
        steps["anchor"].append(round_dir.name)
        return _write_anchor(round_dir)

    monkeypatch.setattr(cohort, "open_round", tracking_open)
    monkeypatch.setattr(cohort, "collect_responses", tracking_collect)
    monkeypatch.setattr(cohort, "anchor_pretruth_to_channel", tracking_anchor)

    result = cohort.activate(
        root=root, plan_path=tmp_path / "plan.json", miners_path=miners, resume=True,
    )
    assert result["status"] == "activated"
    # open-only round: no re-open, but collect+anchor ran. collected round: anchor only.
    assert open_only["round_id"] not in steps["open"]
    assert open_only["round_id"] in steps["collect"]
    assert collected_only["round_id"] not in steps["open"]
    assert collected_only["round_id"] not in steps["collect"]
    assert collected_only["round_id"] in steps["anchor"]


def test_resume_refuses_corrupt_evidence_and_roster_swaps(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    miners = tmp_path / "miners.json"
    miners.write_text(json.dumps([{"id": "m1", "url": "http://x", "uid": 1, "hotkey": "hk", "operator": "op1"}]))
    root = tmp_path / "cohort"
    root.mkdir()

    specs = sorted((spec for wave in calendar() for spec in wave["rounds"]),
                   key=lambda s: s["response_deadline"])
    corrupt = root / specs[0]["round_id"]
    corrupt.mkdir()
    (corrupt / "round.json").write_text("{not json")

    result = cohort.activate(root=root, plan_path=tmp_path / "plan.json",
                             miners_path=miners, resume=True)
    assert result["status"] == "error"
    assert "corrupt or contradicts" in result["errors"][0]["error"]
    assert result["completed_rounds"] == 0

    # Roster pinning: a different roster file must never continue a started cohort.
    (corrupt / "round.json").write_text(json.dumps({"round_id": specs[0]["round_id"], "status": "open"}))
    (root / "miners-cohort.json").write_text(json.dumps([{"id": "someone-else"}]))
    with pytest.raises(ValueError, match="pinned roster"):
        cohort.activate(root=root, plan_path=tmp_path / "plan.json",
                        miners_path=miners, resume=True)


def test_resume_plan_rewrite_never_changes_existing_pins(tmp_path, monkeypatch):
    _fakes(monkeypatch)
    monkeypatch.setattr(cohort, "utcnow", lambda: FIRST_DEADLINE - timedelta(hours=2))
    first = _run(tmp_path, monkeypatch)
    assert first["status"] == "activated"

    plan_path = tmp_path / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan[0]["rounds"] = {rid: "tampered" for rid in plan[0]["rounds"]}
    plan_path.write_text(json.dumps(plan))

    miners = tmp_path / "miners.json"
    with pytest.raises(ValueError, match="missing or differs"):
        cohort.activate(root=tmp_path / "cohort", plan_path=plan_path,
                        miners_path=miners, resume=True)


def test_anchor_verified_already_present_counts_as_complete(tmp_path):
    round_dir = tmp_path / "round"
    round_dir.mkdir()
    digest_content = json.dumps({"responses": ["frozen"]})
    (round_dir / "round.json").write_text(json.dumps({"round_id": "round", "status": "responses_collected"}))
    (round_dir / "pretruth.json").write_text(digest_content)
    (round_dir / "pretruth.json.ots").write_text("ots-pending")
    _write_anchor(round_dir, status="already_present")

    assert cohort._round_evidence_state(round_dir) == "complete"

    anchor = json.loads((round_dir / "chain-anchor.json").read_text())
    anchor["pretruth_sha256"] = "0" * 64
    (round_dir / "chain-anchor.json").write_text(json.dumps(anchor))
    assert cohort._round_evidence_state(round_dir) == "inconsistent"


def test_cohort_roster_requires_unique_explicit_operator_seats():
    with pytest.raises(ValueError, match="explicit operator"):
        cohort.validate_cohort_roster([{"id": "m1", "url": "http://x"}])

    with pytest.raises(ValueError, match="multiple weight-bearing seats"):
        cohort.validate_cohort_roster([
            {"id": "m1", "uid": 1, "hotkey": "hk1", "url": "http://x", "operator": "same"},
            {"id": "m2", "uid": 2, "hotkey": "hk2", "url": "http://y", "operator": "same"},
        ])

    cohort.validate_cohort_roster([
        {"id": "m1", "uid": 1, "hotkey": "hk1", "url": "http://x", "operator": "op1"},
        {"id": "m2", "uid": 2, "hotkey": "hk2", "url": "http://y", "operator": "op2"},
    ])


def test_cohort_roster_normalizes_operator_and_rejects_duplicate_chain_fields():
    base = {"id": "m1", "uid": 1, "hotkey": "HK1", "url": "http://1.2.3.4:8917", "operator": "OpOne"}
    duplicate_operator = [base, {**base, "id": "m2", "uid": 2, "hotkey": "HK2",
                                 "url": "http://5.6.7.8:8917", "operator": " opone "}]
    with pytest.raises(ValueError, match="multiple weight-bearing seats"):
        cohort.validate_cohort_roster(duplicate_operator)

    for field, value in [
        ("uid", 1),
        ("hotkey", "hk1"),
        ("url", "http://1.2.3.4:8917"),
    ]:
        rows = [base, {**base, "id": "m2", "uid": 2, "hotkey": "HK2",
                       "url": "http://5.6.7.8:8917", "operator": "op2", field: value}]
        with pytest.raises(ValueError, match=f"duplicate {field}"):
            cohort.validate_cohort_roster(rows)

    missing = [{**base, "id": "m2", "uid": "", "operator": "op2"}]
    with pytest.raises(ValueError, match="missing required uid"):
        cohort.validate_cohort_roster(missing)
