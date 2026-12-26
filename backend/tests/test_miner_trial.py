"""Offline practice-trial tests: public tune rows only, no connections."""

import socket

import pytest

from aeroloop_subnet.miner_trial import trial
from aeroloop_subnet.protocol import CorrectionResponse, with_commitment


def test_practice_uses_only_public_training_rows(monkeypatch):
    monkeypatch.delenv('TOURNAMENT_WINDOWS', raising=False)
    seen = []

    def solve(challenge):
        assert challenge.challenge_id.startswith('practice-')
        assert all('2026-12-19' <= row.timestamp < '2026-12-23'
                   for row in challenge.tune)
        assert challenge.tune_cutoff == challenge.tune[-1].timestamp
        seen.append(challenge.challenge_id)
        return with_commitment(CorrectionResponse(
            challenge_id=challenge.challenge_id,
            params=challenge.incumbent_params))

    def offline(*args, **kwargs):
        pytest.fail('practice must not connect')

    monkeypatch.setattr(socket.socket, 'connect', offline)
    result = trial(solve)
    assert result['competition_evidence'] is False
    assert len(set(seen)) == len(result['cases']) == 6
    assert all(row['quality_credit'] == 0 for row in result['cases'])
    assert {row['species'] for row in result['cases']} == {'PM10', 'PM25'}


def test_practice_refuses_uncommitted_response(monkeypatch):
    monkeypatch.delenv('TOURNAMENT_WINDOWS', raising=False)
    with pytest.raises(ValueError, match='invalid solver response'):
        trial(lambda c: CorrectionResponse(
            challenge_id=c.challenge_id, params=c.incumbent_params))
