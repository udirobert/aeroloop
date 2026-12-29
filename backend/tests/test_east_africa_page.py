import json
from pathlib import Path

import east_africa_snapshot as snapshot_builder

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = ROOT / "frontend" / "east-africa-evidence.json"
PAGE_PATH = ROOT / "frontend" / "east-africa.html"
PROBE_PATH = ROOT / "submission" / "evidence" / "uganda-mendeley-airqo-probe-2026-12-29.json"


def snapshot():
    return json.loads(SNAPSHOT_PATH.read_text())


def test_daily_means_and_merged_series():
    series = {
        "2020-08-14 00:00": 10.0,
        "2020-08-14 01:00": 20.0,
        "2020-08-15 00:00": 30.0,
    }
    rows = snapshot_builder.merged_daily_series(series, {}, series)
    assert rows[0]["date"] == "2020-08-14"
    assert rows[0]["v1"] == 15.0
    assert rows[0]["v1_hours"] == 2
    assert rows[0]["v2"] is None
    assert rows[1]["reference"] == 30.0


def test_snapshot_matches_probe_metrics_and_preserves_caveats():
    data = snapshot()
    probe = json.loads(PROBE_PATH.read_text())
    candidate = next(item for item in probe["analysis"]["candidates"] if item["site_id"] == "site_88")

    assert data["metrics"]["v1_vs_reference"]["mae"] == round(
        candidate["v1"]["comparison"]["score"]["hourly"]["mae"], 3)
    assert data["metrics"]["v2_vs_reference"]["mae"] == round(
        candidate["v2"]["comparison"]["score"]["hourly"]["mae"], 3)
    assert data["metrics"]["time_split_20pct"]["v1_scale_bias_corrected_holdout"]["mae"] == (
        candidate["time_split_ablation"]["results"][0]["v1_scale_bias_corrected_holdout"]["mae"])
    assert data["probe"]["status"] == "evidence_probe_not_audit_verdict"
    assert data["probe"]["version1_status"].endswith("unconfirmed")
    assert any("PM2.5-only" in caveat for caveat in data["caveats"])
    assert any("duplicate series" in caveat for caveat in data["caveats"])
    assert data["integrity"]["all_download_hashes_match"] is True


def test_snapshot_series_are_bounded_valid_pm25_values():
    data = snapshot()
    assert len(data["hourly_window"]["points"]) == 336
    assert len(data["daily_series"]) > 150
    for rows in (data["hourly_window"]["points"], data["daily_series"]):
        for row in rows:
            for key in ("reference", "v1", "v2"):
                value = row[key]
                assert value is None or 0 <= value < 500


def test_page_is_honest_interactive_and_accessible():
    html = PAGE_PATH.read_text()
    assert 'href="/static/east-africa-evidence.json"' in html
    assert "Probe — no audit verdict yet" in html
    assert "PM2.5 only" in html
    assert "not yet confirmed as raw" in html
    assert "not independent validation" in html
    assert "CC BY 4.0" in html
    assert "construction PM10" in html
    assert 'role="group" aria-label="Evidence state summary"' in html
    assert 'tabindex="0"' in html
    assert "ArrowLeft" in html and "ArrowRight" in html


def test_backend_serves_east_africa_route():
    main_py = (ROOT / "backend" / "main.py").read_text()
    assert '@app.get("/east-africa", response_class=HTMLResponse)' in main_py
    assert '"east-africa.html"' in main_py
