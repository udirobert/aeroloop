from datetime import datetime, timedelta, timezone

import pytest

import trust


def _triples(n_days=8, hours=18):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    out = []
    for d in range(n_days):
        reference = 10.0 + 2.0 * d
        for h in range(hours):
            ts = (start + timedelta(days=d, hours=h)).isoformat()
            out.append((ts, reference * 1.02 + 0.1, reference))
    return out


def test_pm10_band_uses_nrmse_only():
    score = trust.score_triples(_triples(), species="PM10")
    assert score["species"] == "PM10"
    assert "PM10" in score["standard"]
    assert "nrmse_le_30pct" in score["epa_checks"]
    assert "intercept_within_pm5" not in score["epa_checks"]
    assert "rmse_le_7_or_nrmse_le_30pct" not in score["epa_checks"]
    assert score["status"] == "fit"


def test_pm25_keeps_absolute_targets():
    score = trust.score_triples(_triples())
    assert score["species"] == "PM25"
    assert "intercept_within_pm5" in score["epa_checks"]
    assert "rmse_le_7_or_nrmse_le_30pct" in score["epa_checks"]
    assert "nrmse_le_30pct" not in score["epa_checks"]


def test_negative_concentrations_dropped_and_counted():
    poisoned = _triples() + [
        ("2026-01-09T00:00:00+00:00", -1.0, 10.0),
        ("2026-01-09T01:00:00+00:00", 10.0, -2.0),
    ]
    score = trust.score_triples(poisoned, species="PM25")
    qf = score["quality_filter"]
    assert qf["dropped"] == {"negative_subject": 1, "negative_reference": 1}
    assert qf["dropped_total"] == 2
    assert score["n_days"] == 8
    assert score["hourly"]["n"] == 8 * 18


def test_unknown_species_rejected():
    with pytest.raises(ValueError):
        trust.score_triples(_triples(), species="NO2")
