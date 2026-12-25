import json
from pathlib import Path

from aeroloop_subnet import forward_wave


def make_rounds(tmp_path, names=("round1", "round2")):
    rounds = []
    for name in names:
        path = tmp_path / name
        path.mkdir()
        rounds.append(path)
    return rounds


def test_forward_wave_retries_until_all_rounds_score_then_aggregates(tmp_path, monkeypatch):
    rounds = make_rounds(tmp_path)
    failed_once = {"round2": False}

    def fake_score(round_dir, **kwargs):
        round_dir = Path(round_dir)
        if round_dir.name == "round2" and not failed_once["round2"]:
            failed_once["round2"] = True
            raise RuntimeError("only 0 aligned holdout rows available; retry after archive publication")
        (round_dir / "score.json").write_text(json.dumps({"ok": True}) + "\n")
        return {
            "forward_round": {"round_id": round_dir.name},
            "weights": {"miner-a": 1.0},
        }

    aggregate_calls = []

    def fake_aggregate(round_dirs, **kwargs):
        aggregate_calls.append((list(round_dirs), kwargs))
        return {
            "kind": "aeroloop-subnet-forward-aggregate-v1",
            "round_count": len(round_dirs),
            "weights": {"miner-a": 1.0},
        }

    monkeypatch.setattr(forward_wave, "score_round", fake_score)
    monkeypatch.setattr(forward_wave, "aggregate_forward_scores", fake_aggregate)

    report, aggregate = forward_wave.score_forward_wave(
        rounds,
        max_attempts=2,
        retry_delay_seconds=0,
    )

    assert report["kind"] == forward_wave.WAVE_REPORT_KIND
    assert report["status"] == "scored_and_aggregated"
    assert len(report["attempts"]) == 2
    assert report["attempts"][0]["rows"][1]["status"] == "error"
    assert report["attempts"][1]["rows"][1]["status"] == "scored"
    assert aggregate["weights"] == {"miner-a": 1.0}
    assert aggregate_calls[0][1]["set_weights"] is False


def test_forward_wave_returns_incomplete_without_aggregating(tmp_path, monkeypatch):
    rounds = make_rounds(tmp_path, names=("round1",))

    def always_fail(round_dir, **kwargs):
        raise RuntimeError("retry after archive publication")

    def forbidden_aggregate(round_dirs, **kwargs):
        raise AssertionError("must not aggregate an incomplete wave")

    monkeypatch.setattr(forward_wave, "score_round", always_fail)
    monkeypatch.setattr(forward_wave, "aggregate_forward_scores", forbidden_aggregate)

    report, aggregate = forward_wave.score_forward_wave(
        rounds,
        max_attempts=2,
        retry_delay_seconds=0,
    )

    assert report["status"] == "incomplete_waiting_for_archives_or_error_resolution"
    assert report["all_rounds_scored"] is False
    assert aggregate is None
    assert len(report["attempts"]) == 2


def test_forward_wave_reports_aggregation_failure_after_scoring(tmp_path, monkeypatch):
    rounds = make_rounds(tmp_path, names=("round1",))

    def fake_score(round_dir, **kwargs):
        round_dir = Path(round_dir)
        (round_dir / "score.json").write_text(json.dumps({"ok": True}) + "\n")
        return {"forward_round": {"round_id": round_dir.name}, "weights": {}}

    def broken_aggregate(round_dirs, **kwargs):
        raise ValueError("failed forward-round integrity validation")

    monkeypatch.setattr(forward_wave, "score_round", fake_score)
    monkeypatch.setattr(forward_wave, "aggregate_forward_scores", broken_aggregate)

    report, aggregate = forward_wave.score_forward_wave(rounds, retry_delay_seconds=0)

    assert report["status"] == "aggregation_failed"
    assert report["all_rounds_scored"] is True
    assert "integrity validation" in report["aggregation_error"]
    assert aggregate is None
