"""Daily challenge calendar and staging tests (offline; no real requests)."""

import json
from datetime import datetime, timedelta, timezone

import asyncio

import pytest

from aeroloop_subnet import daily_challenges as daily

READY = datetime(2027, 1, 4, 3, 0, tzinfo=timezone.utc)


def run(coro):
    return asyncio.run(coro)


def fake_open_round(calls, fail_on=None):
    async def fake(round_dir, **spec):
        calls.append(round_dir)
        if fail_on is not None and len(calls) == fail_on:
            raise RuntimeError('fetch failed')
        round_dir.mkdir(parents=True)
        (round_dir / 'round.json').write_text(json.dumps({
            'challenge': {'tune': [
                {'timestamp': spec['tune_start'].isoformat()},
                {'timestamp': spec['tune_end'].isoformat()},
            ]},
        }))
        return json.loads((round_dir / 'round.json').read_text())
    return fake


@pytest.fixture
def staging(tmp_path, monkeypatch):
    monkeypatch.setattr(daily, 'STAGING', tmp_path / 'staging')
    return tmp_path / 'staging'


def test_calendar_shape():
    waves = daily.calendar()
    assert len(waves) == 7
    days = [w['day'] for w in waves]
    assert days == [(daily.FIRST + timedelta(days=i)).date().isoformat()
                    for i in range(7)]
    ids = [r['round_id'] for w in waves for r in w['rounds']]
    assert len(ids) == 42 and len(set(ids)) == 42
    for w in waves:
        assert {r['subject_uid'] for r in w['rounds']} == {u for u, _ in daily.PAIRS}
        assert {r['species'] for r in w['rounds']} == {'PM25', 'PM10'}
        for r in w['rounds']:
            # Common six-day (144h) inclusive training window after wave 2 ends.
            assert r['tune_start'] == daily.FIRST - timedelta(days=8)
            assert r['tune_end'] == daily.FIRST - timedelta(days=2, hours=1)
            assert (r['tune_end'] - r['tune_start']) == timedelta(hours=143)
            assert r['response_deadline'] == r['holdout_start'] - timedelta(hours=4)
            assert w['prepare_from'] == r['holdout_start'] - timedelta(hours=21)


def test_not_due_outside_and_early(staging, monkeypatch):
    outside = datetime(2027, 1, 10, tzinfo=timezone.utc)
    monkeypatch.setattr(daily, 'utcnow', lambda: outside)
    calls = []
    monkeypatch.setattr(daily, 'open_round', fake_open_round(calls))
    assert run(daily.prepare_due()) == {'status': 'not_due'}
    early = datetime(2027, 1, 4, 0, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(daily, 'utcnow', lambda: early)
    assert run(daily.prepare_due()) == {'status': 'not_due'}
    assert calls == []


def test_late_rejected_before_fetch(staging, monkeypatch):
    late = READY + timedelta(hours=18)  # 21:00, past the 20:00 deadline
    monkeypatch.setattr(daily, 'utcnow', lambda: late)
    calls = []
    monkeypatch.setattr(daily, 'open_round', fake_open_round(calls))
    with pytest.raises(ValueError, match='missed response deadline'):
        run(daily.prepare_due())
    assert calls == []


def test_atomic_success_and_rerun(staging, monkeypatch):
    monkeypatch.setattr(daily, 'utcnow', lambda: READY)
    calls = []
    monkeypatch.setattr(daily, 'open_round', fake_open_round(calls))
    result = run(daily.prepare_due())
    assert result['status'] == 'staged_for_review'
    target = staging / '2027-01-05'
    assert target.is_dir()
    assert len(list(target.iterdir())) == 6
    assert len(calls) == 6
    calls.clear()
    with pytest.raises(ValueError, match='already staged'):
        run(daily.prepare_due())
    assert calls == []


def test_mid_batch_failure_leaves_no_partial(staging, monkeypatch):
    monkeypatch.setattr(daily, 'utcnow', lambda: READY)
    calls = []
    monkeypatch.setattr(daily, 'open_round', fake_open_round(calls, fail_on=2))
    with pytest.raises(RuntimeError, match='fetch failed'):
        run(daily.prepare_due())
    assert not (staging / '2027-01-05').exists()


def test_wrong_tune_window_leaves_no_partial(staging, monkeypatch):
    monkeypatch.setattr(daily, 'utcnow', lambda: READY)

    async def bad(round_dir, **spec):
        round_dir.mkdir(parents=True)
        state = {'challenge': {'tune': [
            {'timestamp': (spec['tune_end'] + timedelta(days=1)).isoformat()},
        ]}}
        (round_dir / 'round.json').write_text(json.dumps(state))
        return state

    monkeypatch.setattr(daily, 'open_round', bad)
    with pytest.raises(ValueError, match='unexpected tuning window'):
        run(daily.prepare_due())
    assert not (staging / '2027-01-05').exists()


def test_symlink_root_refused(tmp_path, monkeypatch):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'staging'
    link.symlink_to(real)
    monkeypatch.setattr(daily, 'STAGING', link)
    monkeypatch.setattr(daily, 'utcnow', lambda: READY)
    monkeypatch.setattr(daily, 'open_round', fake_open_round([]))
    with pytest.raises(ValueError, match='symlinked staging'):
        run(daily.prepare_due())
