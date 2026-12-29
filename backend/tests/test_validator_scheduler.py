import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import aeroloop_subnet.scheduled_wave as sw
import aeroloop_subnet.validator_scheduler as vs
from aeroloop_subnet.validator import INCENTIVE_V03
from aeroloop_subnet.scheduled_wave import attempt_wave, inspect_wave, load_plan
from aeroloop_subnet.validator_scheduler import _open_db, export_wave, main, status_report, tick

REPO = Path(__file__).resolve().parents[2]
ROUND_NAMES = ("round1", "round2f-sc83819")
WAITING = datetime(2026, 12, 26, 23, 59, tzinfo=timezone.utc)
READY = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)


def copy_source(tmp_path, names=ROUND_NAMES):
    origin = REPO / "submission" / "forward-rounds"
    source = tmp_path / "source"
    source.mkdir(parents=True)
    for name in names:
        target = source / name
        shutil.copytree(origin / name, target, ignore=shutil.ignore_patterns("score.json"))
        state = json.loads((target / "round.json").read_text())
        state["status"] = "responses_collected"
        state.pop("score", None)
        (target / "round.json").write_text(json.dumps(state))
    shutil.copy(origin / "miners-wave1.json", source / "miners-wave1.json")
    return source


def write_plan(tmp_path, names=ROUND_NAMES, wave_id="wave-t", holdout_day="2026-12-26",
               weather="neutral-placeholder"):
    source = tmp_path / "source"
    rounds = {
        name: hashlib.sha256((source / name / "pretruth.json").read_bytes()).hexdigest()
        for name in names
    }
    plan = [{
        "id": wave_id,
        "source": "source",
        "miners": "miners-wave1.json",
        "holdout_day": holdout_day,
        "weather": weather,
        "rounds": rounds,
    }]
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan))
    return path


def load(tmp_path, **kwargs):
    return load_plan(write_plan(tmp_path, **kwargs))


def test_inspect_wave_waiting_then_ready(tmp_path):
    copy_source(tmp_path)
    wave = load(tmp_path)[0]
    waiting = inspect_wave(wave, WAITING)
    assert waiting["status"] == "WAITING_FOR_TRUTH"
    assert waiting["not_before"] == "2026-12-27T00:00:00+00:00"
    assert waiting["round_count"] == 2
    assert inspect_wave(wave, READY)["status"] == "READY_TO_SCORE"


def test_inspect_wave_tamper_guards(tmp_path):
    source = copy_source(tmp_path)
    good = load(tmp_path)[0]

    bad_pin = dict(good, rounds={name: "0" * 64 for name in good["rounds"]})
    with pytest.raises(ValueError):
        inspect_wave(bad_pin, READY)

    (source / "round1" / "chain-anchor.json").unlink()
    with pytest.raises((OSError, ValueError)):
        inspect_wave(good, READY)

    source2 = copy_source(tmp_path / "second")
    wave2 = load(tmp_path / "second", weather="open-meteo-reference-coordinates")[0]
    with pytest.raises(ValueError, match="weather"):
        inspect_wave(wave2, READY)

    roster = json.loads((source2 / "miners-wave1.json").read_text())
    roster[0]["url"] = "http://203.0.113.99:8000"
    (source2 / "miners-wave1.json").write_text(json.dumps(roster))
    wave3 = load(tmp_path / "second", weather="neutral-placeholder")[0]
    with pytest.raises(ValueError, match="roster"):
        inspect_wave(wave3, READY)


def test_dry_run_cli_no_db_no_writes_one_broken_wave_ok(tmp_path, capsys):
    copy_source(tmp_path)
    copy_source(tmp_path / "w2", names=("round3f-sc58553",))
    plan_path = write_plan(tmp_path)
    waves = json.loads(plan_path.read_text())
    waves.append({
        "id": "wave-broken",
        "source": "w2/source",
        "miners": "miners-wave1.json",
        "holdout_day": "2026-12-26",
        "weather": "neutral-placeholder",
        "rounds": {"round3f-sc58553": "0" * 64},
    })
    plan_path.write_text(json.dumps(waves))
    db_path = tmp_path / "never.db"

    assert main(["--plan", str(plan_path), "--db", str(db_path)]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "error" and out["mode"] == "dry-run"
    statuses = {w["id"]: w["status"] for w in out["waves"]}
    assert statuses["wave-broken"] == "MANUAL_REVIEW_REQUIRED"
    assert statuses["wave-t"] in ("WAITING_FOR_TRUTH", "READY_TO_SCORE")
    assert not db_path.exists()


def incomplete_report():
    return {"attempts": [], "status": "incomplete_waiting_for_archives_or_error_resolution"}


def test_tick_retry_checkpoint_approval_and_export(tmp_path, capsys, monkeypatch):
    copy_source(tmp_path)
    waves = load(tmp_path)
    db_path = str(tmp_path / "sched.db")

    calls = []
    monkeypatch.setattr(vs, "attempt_wave", lambda w, c, n: (
        calls.append(dict(c)) or (incomplete_report(), {"round1": {"sentinel": 1}}, None)))
    db = _open_db(db_path)
    reports = tick(db, waves, READY)
    assert reports == [{"id": "wave-t", "status": "RETRY_PENDING",
                        "error": "Incomplete archives or scoring error; see attempt report"}]
    assert calls == [{}]
    db.close()

    db = _open_db(db_path)
    early = tick(db, waves, READY + timedelta(minutes=29))
    assert early[0]["skipped"] is True and len(calls) == 1

    monkeypatch.setattr(vs, "attempt_wave", lambda w, c, n: (
        calls.append(dict(c)) or (
            {"attempts": [], "status": "scored_and_aggregated"},
            {**c, "round2f-sc83819": {"sentinel": 2}},
            {"weights": {"a": 1.0}, "round_count": 2},
        )))
    reports = tick(db, waves, READY + timedelta(minutes=30))
    assert reports[0]["status"] == "AWAITING_APPROVAL"
    assert calls[1] == {"round1": {"sentinel": 1}}  # checkpoint resumed
    assert db.execute("SELECT COUNT(*) FROM history").fetchone()[0] == 2

    again = tick(db, waves, READY + timedelta(hours=3))
    assert again[0]["skipped"] is True and len(calls) == 2  # terminal never reruns

    rows = status_report(db)
    assert rows[0]["status"] == "AWAITING_APPROVAL"
    assert rows[0]["attempts"] == 2 and rows[0]["scored_rounds"] == 2
    db.close()

    out_dir = tmp_path / "export-new"
    db = _open_db(db_path, readonly=True)
    result = export_wave(db, waves[0], out_dir)
    db.close()
    assert (out_dir / "round1" / "score.json").is_file()
    assert json.loads((out_dir / "aggregate.json").read_text())["weights"] == {"a": 1.0}
    assert len(json.loads((out_dir / "attempts.json").read_text())) == 2
    assert result["status"] == "AWAITING_APPROVAL"
    with pytest.raises(OSError):
        db = _open_db(db_path, readonly=True)
        try:
            export_wave(db, waves[0], out_dir)  # never overwrites
        finally:
            db.close()

    assert main(["--plan", str(write_plan(tmp_path)), "--db", db_path, "--status"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["waves"][0]["id"] == "wave-t"


def test_export_rejects_wrong_plan_and_db_inside_source(tmp_path, capsys, monkeypatch):
    copy_source(tmp_path)
    waves = load(tmp_path)
    db_path = str(tmp_path / "sched.db")
    monkeypatch.setattr(vs, "attempt_wave", lambda w, c, n: (
        {"attempts": [], "status": "scored_and_aggregated"}, {"round1": {"s": 1}},
        {"weights": {"a": 1.0}}))
    db = _open_db(db_path)
    tick(db, waves, READY)
    db.close()

    other = tmp_path / "other"
    copy_source(other)
    other_plan = write_plan(other, wave_id="wave-t")
    assert main(["--plan", str(other_plan), "--db", db_path,
                 "--export", "wave-t", "--out", str(tmp_path / "x")]) == 1
    assert "different plan" in capsys.readouterr().out

    assert main(["--plan", str(other_plan), "--db", db_path,
                 "--export", "no-such-wave", "--out", str(tmp_path / "x")]) == 1
    assert "not in the supplied plan" in capsys.readouterr().out

    plan_path = write_plan(tmp_path)
    assert main(["--plan", str(plan_path), "--db", str(tmp_path / "source" / "sched.db"),
                 "--tick"]) == 1
    assert "inside a wave source" in capsys.readouterr().out
    assert not (tmp_path / "source" / "sched.db").exists()

    assert main(["--plan", str(plan_path), "--db", db_path,
                 "--export", "wave-t", "--out", str(tmp_path / "source" / "exp")]) == 1
    assert "inside a wave source" in capsys.readouterr().out


def test_plan_change_after_enrolment_refuses(tmp_path, monkeypatch):
    copy_source(tmp_path)
    waves = load(tmp_path)
    db = _open_db(str(tmp_path / "sched.db"))
    monkeypatch.setattr(vs, "attempt_wave", lambda *a: pytest.fail("must not run"))
    tick(db, waves, WAITING)

    plan_path = tmp_path / "plan.json"
    plan = json.loads(plan_path.read_text())
    plan[0]["weather"] = "tampered"
    plan_path.write_text(json.dumps(plan))
    tampered = load_plan(plan_path)
    reports = tick(db, tampered, READY)
    assert reports[0]["status"] == "MANUAL_REVIEW_REQUIRED"
    assert "plan changed" in reports[0]["error"]
    # drift persists: stored status flips to manual review, evidence kept
    row = db.execute("SELECT * FROM waves WHERE id='wave-t'").fetchone()
    assert row["status"] == "MANUAL_REVIEW_REQUIRED"
    assert row["next_attempt"] is None

    # restoring the original plan must not silently resume attempts
    write_plan(tmp_path)
    restored = load_plan(plan_path)
    reports = tick(db, restored, READY)
    assert reports[0]["status"] == "MANUAL_REVIEW_REQUIRED"
    assert db.execute("SELECT attempts FROM waves").fetchone()[0] == 0
    db.close()


def test_zero_weight_terminal_and_retry_cap(tmp_path, monkeypatch):
    copy_source(tmp_path)
    waves = load(tmp_path)
    db = _open_db(str(tmp_path / "sched.db"))

    monkeypatch.setattr(vs, "attempt_wave", lambda w, c, n: (
        {"attempts": [], "status": "scored_and_aggregated"}, {"round1": {"s": 1}},
        {"weights": {"a": 0.0}}))
    reports = tick(db, waves, READY)
    assert reports[0]["status"] == "NO_POSITIVE_IMPROVEMENT"
    assert tick(db, waves, READY + timedelta(hours=1))[0]["skipped"] is True
    db.close()

    db = _open_db(str(tmp_path / "retry.db"))
    monkeypatch.setattr(vs, "attempt_wave", lambda w, c, n: (incomplete_report(), c, None))
    moment = READY
    for _ in range(vs.MAX_ATTEMPTS - 1):
        assert tick(db, waves, moment)[0]["status"] == "RETRY_PENDING"
        moment += timedelta(minutes=30)
    assert tick(db, waves, moment)[0]["status"] == "MANUAL_REVIEW_REQUIRED"
    assert db.execute("SELECT attempts FROM waves").fetchone()[0] == vs.MAX_ATTEMPTS
    db.close()


def test_overlapping_writers_rejected(tmp_path, monkeypatch):
    copy_source(tmp_path)
    waves = load(tmp_path)
    db1 = _open_db(str(tmp_path / "sched.db"))
    db2 = _open_db(str(tmp_path / "sched.db"))
    monkeypatch.setattr(vs, "attempt_wave", lambda *a: pytest.fail("must not run"))
    db1.execute("BEGIN IMMEDIATE")
    with pytest.raises(sqlite3.OperationalError):
        tick(db2, waves, READY)
    db1.rollback()
    db1.close()
    db2.close()


def test_refuses_foreign_database_and_missing_db(tmp_path, capsys):
    foreign = tmp_path / "foreign.db"
    conn = sqlite3.connect(str(foreign))
    conn.execute("CREATE TABLE other(x)")
    conn.close()
    with pytest.raises(ValueError, match="scheduler tables"):
        _open_db(str(foreign))
    assert main(["--db", str(tmp_path / "missing.db"), "--status"]) == 1
    assert "does not exist" in capsys.readouterr().out


def test_attempt_wave_temp_staging_with_fake_runner(tmp_path, monkeypatch):
    source = copy_source(tmp_path)
    waves = load(tmp_path)
    wave = waves[0]

    def fake(directories, **kwargs):
        assert kwargs == {"max_attempts": 1, "set_weights": False, "incentive_version": INCENTIVE_V03}
        assert all(path.parent != source for path in directories)
        for path in directories:
            (path / "score.json").write_text("{}")
        rows = [{"round_dir": str(p)} for p in directories]
        return (
            {"attempts": [{"rows": rows}]},
            {"round_count": len(rows), "synthetic": False, "rounds": rows,
             "weights": {"a": 1.0}},
        )

    monkeypatch.setattr(sw, "score_forward_wave", fake)
    report, scores, proposal = attempt_wave(wave, {}, READY)
    assert set(scores) == set(ROUND_NAMES)
    assert proposal["weights"] == {"a": 1.0}
    assert all("/" not in row["round_dir"] for row in report["attempts"][0]["rows"])
    assert all("/" not in row["round_dir"] for row in proposal["rounds"])
    assert not any((source / name / "score.json").exists() for name in ROUND_NAMES)


def test_attempt_wave_rejects_bad_checkpoint_before_runner(tmp_path, monkeypatch):
    copy_source(tmp_path)
    wave = load(tmp_path)[0]
    called = []
    monkeypatch.setattr(sw, "score_forward_wave", lambda *a, **k: called.append(1))

    with pytest.raises(ValueError, match="unexpected cached score"):
        attempt_wave(wave, {"unknown-round": {}}, READY)
    with pytest.raises(ValueError, match="invalid checkpoint"):
        attempt_wave(wave, {"round1": {"forward_round": {}}}, READY)
    assert called == []


def test_attempt_wave_replays_valid_cached_score(tmp_path, monkeypatch):
    copy_source(tmp_path)
    wave = load(tmp_path)[0]
    state = json.loads((tmp_path / "source" / "round1" / "round.json").read_text())
    cached_score = {"forward_round": {**state, "commit_before_truth": True}}

    def fake(directories, **kwargs):
        scored = [p for p in directories if (p / "score.json").is_file()]
        assert scored == [directories[0]]  # round1 replayed from cache, not re-scored
        for path in directories:
            if not (path / "score.json").is_file():
                (path / "score.json").write_text("{}")
        rows = [{"round_dir": str(p)} for p in directories]
        return ({"attempts": [{"rows": rows}]},
                {"round_count": len(rows), "synthetic": False, "rounds": rows,
                 "weights": {"a": 1.0}})

    monkeypatch.setattr(sw, "score_forward_wave", fake)
    report, scores, proposal = attempt_wave(wave, {"round1": cached_score}, READY)
    assert scores["round1"] == cached_score  # cached score kept byte-for-byte
    assert set(scores) == set(ROUND_NAMES)


def test_end_to_end_offline_retry_with_real_runner(tmp_path, monkeypatch):
    """Real tick + attempt_wave + score_forward_wave with stubbed fetch/scoring."""
    import aeroloop_subnet.forward_round as fr

    source = copy_source(tmp_path)
    waves = load(tmp_path)
    db = _open_db(str(tmp_path / "sched.db"))

    fetched = []

    async def fake_fetch(state):
        fetched.append(state["round_id"])
        return [{"timestamp": f"2026-12-26T{hour:02d}:00:00+00:00"} for hour in range(24)]

    round2_id = json.loads(
        (source / "round2f-sc83819" / "round.json").read_text())["round_id"]
    failed_once = {"done": False}

    def fake_evaluate(challenge, responses, holdout, **kwargs):
        if challenge.challenge_id == round2_id and not failed_once["done"]:
            failed_once["done"] = True
            raise RuntimeError("scoring error after fetch")
        return {
            "miners": [{"miner_id": "miner-a", "raw_credit": 1.0},
                       {"miner_id": "miner-b", "raw_credit": 0.0}],
            "integrity_notes": [],
            "synthetic": False,
            "incentive_version": kwargs.get("incentive_version", INCENTIVE_V03),
        }

    monkeypatch.setattr(fr, "_fetch_holdout_for_state", fake_fetch)
    monkeypatch.setattr(fr, "evaluate_round", fake_evaluate)
    monkeypatch.setattr(fr, "utcnow", lambda: READY)

    first = tick(db, waves, READY)
    assert first[0]["status"] == "RETRY_PENDING"
    assert not any((source / name / "score.json").exists() for name in ROUND_NAMES)

    second = tick(db, waves, READY + timedelta(minutes=30))
    assert second[0]["status"] == "AWAITING_APPROVAL"
    row = db.execute("SELECT * FROM waves WHERE id='wave-t'").fetchone()
    scores = json.loads(row["scores"])
    assert set(scores) == set(ROUND_NAMES)
    proposal = json.loads(row["proposal"])
    assert proposal["weights"] == {"miner-a": 1.0, "miner-b": 0.0}

    round1_id = json.loads((source / "round1" / "round.json").read_text())["round_id"]
    assert fetched.count(round1_id) == 1   # cached checkpoint replayed, not refetched
    assert fetched.count(round2_id) == 2   # retried after the injected failure
    assert not any((source / name / "score.json").exists() for name in ROUND_NAMES)
    db.close()
