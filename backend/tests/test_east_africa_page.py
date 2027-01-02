import json
from pathlib import Path

import east_africa_snapshot as snapshot_builder

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = ROOT / "frontend" / "east-africa-evidence.json"
PAGE_PATH = ROOT / "frontend" / "east-africa.html"
EVIDENCE_PAGE_PATH = ROOT / "frontend" / "east-africa-evidence.html"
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
    assert 'href="/east-africa/evidence"' in html
    assert "Probe — no audit verdict yet" in html
    assert "PM2.5 only" in html
    assert "not yet confirmed as raw" in html
    assert "not independent validation" in html
    assert "CC BY 4.0" in html
    assert "construction PM10" in html
    assert 'role="group" aria-label="Evidence state summary"' in html
    assert 'tabindex="0"' in html
    assert "ArrowLeft" in html and "ArrowRight" in html


def test_backend_serves_east_africa_route(temp_db):
    # Retired 2027-01-02: HTML pages redirect to the Evidence hub Uganda
    # card; files stay on disk unrouted for rollback.
    from fastapi.testclient import TestClient
    import main

    main_py = (ROOT / "backend" / "main.py").read_text()
    assert '@app.get("/east-africa", response_class=HTMLResponse)' in main_py
    assert 'RedirectResponse("/evidence#uganda"' in main_py
    assert '"east-africa.html"' not in main_py
    with TestClient(main.app) as client:
        page = client.get("/east-africa", follow_redirects=False)
        assert page.status_code == 307
        assert page.headers["location"] == "/evidence#uganda"


def test_evidence_pack_is_human_first_and_preserves_machine_access():
    html = EVIDENCE_PAGE_PATH.read_text()
    main_py = (ROOT / "backend" / "main.py").read_text()

    assert '@app.get("/east-africa/evidence", response_class=HTMLResponse)' in main_py
    # retired: route redirects instead of serving the retained HTML file
    assert '"east-africa-evidence.html"' not in main_py
    assert '@app.get("/static/east-africa-evidence.json")' in main_py
    assert 'RedirectResponse("/evidence#uganda"' in main_py
    assert 'request.query_params.get("raw") != "1"' in main_py

    assert "The machine file, made legible." in html
    assert "Probe — no audit verdict yet" in html
    assert "not construction PM10" in html
    assert "Provenance unconfirmed — not yet confirmed raw" in html
    assert "circular/in-sample" in html
    assert 'href="/static/east-africa-evidence.json?raw=1"' in html
    assert 'id="jsonExplorer"' in html
    assert 'id="hashLedger"' in html
    assert 'id="caveatList"' in html
    assert 'id="fingerprintGrid"' in html
    assert 'role="region" aria-label="Structured JSON explorer" tabindex="0"' in html
    assert '<pre tabindex="0"><code id="fullJsonText"></code></pre>' in html
    assert 'role="group" aria-label="Mean absolute error comparison"' in html
    assert "Signed error, hour by hour" in html
    assert 'id="errorLanes"' in html
    assert 'function renderErrorLens' in html
    assert 'function jsonNode' in html
    assert 'details.dataset.loaded' in html


def test_backend_serves_subnet_evidence_product_route(temp_db):
    from fastapi.testclient import TestClient
    import main

    main_py = (ROOT / "backend" / "main.py").read_text()
    assert '@app.get("/subnet-evidence", response_class=HTMLResponse)' in main_py
    with TestClient(main.app) as client:
        response = client.get("/subnet-evidence")
        assert response.status_code == 200
        assert 'class="topbar"' in response.text
        assert '/static/aeroloop-system.css' in response.text
        # consolidated 2027-01-02: subnet page stays live but out of primary nav
        nav = response.text.split("<nav")[1].split("</nav>")[0]
        assert 'href="/subnet-evidence"' not in nav
        assert 'aria-label="Subnet evidence" aria-current="page"' not in response.text


def test_evidence_json_content_negotiation(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        browser = client.get(
            "/static/east-africa-evidence.json",
            headers={"accept": "text/html,application/xhtml+xml"},
            follow_redirects=False,
        )
        assert browser.status_code == 307
        assert browser.headers["location"] == "/evidence#uganda"

        machine = client.get(
            "/static/east-africa-evidence.json",
            headers={"accept": "application/json"},
        )
        assert machine.status_code == 200
        assert machine.json()["kind"] == "aeroloop-east-africa-public-evidence-v1"

        explicit_raw = client.get(
            "/static/east-africa-evidence.json?raw=1",
            headers={"accept": "text/html"},
        )
        assert explicit_raw.status_code == 200
        assert explicit_raw.headers["content-type"].startswith("application/json")

        pack = client.get("/east-africa/evidence", follow_redirects=False)
        assert pack.status_code == 307
        assert pack.headers["location"] == "/evidence#uganda"

        hub = client.get("/evidence")
        assert hub.status_code == 200
        assert 'id="uganda"' in hub.text
        assert "/east-africa/evidence" not in hub.text.split("</nav>")[0]
