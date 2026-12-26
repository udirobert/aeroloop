"""Proposed daily challenge preparation for the January 2027 pilot follow-up.

Stages a week of recurring rounds under ``data/review/daily-challenges`` for
manual review. This module only stages draft rounds — collection, anchoring
and scoring remain separate operator-approved steps. Not enrolled anywhere.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from .forward_round import open_round, utcnow

ROOT = Path(__file__).resolve().parents[2]
STAGING = ROOT / 'data/review/daily-challenges'
FIRST = datetime(2027, 1, 5, tzinfo=timezone.utc)
PAIRS = (('sc:58553', 'NL10937'), ('sc:83819', 'NL50011'), ('sc:89661', 'NL49680'))


def calendar() -> list[dict]:
    # Fixed training across the cohort keeps all pilot and campaign holdouts out of every fit.
    waves = []
    for i in range(7):
        start = FIRST + timedelta(days=i)
        day = start.date().isoformat()
        rounds = []
        for uid, station in PAIRS:
            for species in ('PM25', 'PM10'):
                rounds.append(dict(
                    round_id=f'daily-{day}-{species.lower()}-{uid.replace(":", "")}',
                    subject_uid=uid, subject_type='sds011', reference_station=station,
                    species=species, real_weather=True,
                    tune_start=FIRST - timedelta(days=8),
                    tune_end=FIRST - timedelta(days=2, hours=1),
                    response_deadline=start - timedelta(hours=4),
                    holdout_start=start, holdout_end=start + timedelta(hours=23)))
        waves.append(dict(day=day, prepare_from=start - timedelta(hours=21), rounds=rounds))
    return waves


async def prepare_due() -> dict:
    now = utcnow()
    wave = next((w for w in calendar() if w['prepare_from'].date() == now.date()), None)
    if wave is None or now < wave['prepare_from']:
        return {'status': 'not_due'}
    day = wave['day']
    deadline = wave['rounds'][0]['response_deadline']
    if now >= deadline:
        raise ValueError(f'{day}: missed response deadline')
    if STAGING.resolve() != STAGING:
        raise ValueError('refusing symlinked staging path')
    STAGING.mkdir(parents=True, exist_ok=True)
    target = STAGING / day
    if target.exists() or target.is_symlink():
        raise ValueError(f'{day}: already staged; inspect before continuing')
    with tempfile.TemporaryDirectory(dir=STAGING) as tmp:
        batch = Path(tmp) / day
        for spec in wave['rounds']:
            if utcnow() >= deadline:
                raise ValueError('deadline passed while preparing')
            state = await open_round(batch / spec['round_id'], **spec)
            timestamps = [datetime.fromisoformat(row['timestamp'])
                          for row in state['challenge']['tune']]
            if not timestamps or timestamps != sorted(set(timestamps)) or not (
                    spec['tune_start'] <= timestamps[0] <= timestamps[-1] <= spec['tune_end']):
                raise ValueError('unexpected tuning window')
        if utcnow() >= deadline:
            raise ValueError('deadline passed while preparing')
        # Finalise the whole batch atomically. A concurrent complete directory is non-empty.
        batch.rename(target)
    return {'status': 'staged_for_review', 'day': day, 'out': str(target)}


def main() -> int:
    parser = argparse.ArgumentParser(prog='daily_challenges', allow_abbrev=False)
    parser.add_argument('--prepare', action='store_true',
                        help='stage today\u2019s due wave under data/review/daily-challenges')
    args = parser.parse_args()
    if not args.prepare:
        print(json.dumps({'status': 'proposed', 'waves': calendar()},
                         default=datetime.isoformat, indent=2))
        return 0
    try:
        result = asyncio.run(prepare_due())
    except (OSError, ValueError, RuntimeError, httpx.HTTPError) as exc:
        print(json.dumps({'status': 'error', 'error': str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
