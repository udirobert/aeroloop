"""Proof of Air scene-state provenance and trust-atlas contract."""
from datetime import datetime, timezone

import trust
from models import ErrorRecord, GroundReading, Prediction


def _seed_error(db, station, source, kind, hour=0):
    ts = datetime(2026, 1, 2, hour, tzinfo=timezone.utc)
    feats = {"pm25_model": 10.0, "humidity": 60.0, "wind_speed": 8.0,
             "precipitation": 0.0, "timestamp": ts.isoformat()}
    pred = Prediction(
        station_id=station, timestamp=ts, predicted_pm25=11.0,
        confidence=0.7, strategy_version="v1-baseline",
        agent_version="test", inputs=feats,
        source_timestamps={"test": ts.isoformat()})
    pid = db.save_prediction(pred, kind=kind)
    db.save_reading(GroundReading(
        station_id=station, timestamp=ts, measured_pm25=12.0, source=source))
    db.save_error(ErrorRecord(
        prediction_id=pid, station_id=station, timestamp=ts,
        predicted=11.0, actual=12.0, error=-1.0, abs_error=1.0,
        squared_error=1.0))
    return pid


def test_errors_and_scene_state_carry_truth_provenance(temp_db):
    from fastapi.testclient import TestClient
    import main

    _seed_error(temp_db, "bloomsbury", "synthetic demo (offline stand-in)", "simulated", 0)
    _seed_error(temp_db, "marylebone", "LAQN test reference PM2.5", "hindcast", 1)
    _seed_error(temp_db, "westminster", "LAQN test reference PM2.5", "hindcast", 2)

    with TestClient(main.app) as client:
        errors = client.get("/errors").json()
        assert errors[0]["reading_source"] == "synthetic demo (offline stand-in)"
        assert errors[0]["commit_kind"] == "simulated"
        assert errors[1]["reading_source"] == "LAQN test reference PM2.5"
        assert errors[1]["commit_kind"] == "hindcast"
        assert errors[1]["commit_hash"]

        state = client.get("/scene-state").json()
        assert state["kind"] == "aeroloop-proof-scene-state"
        by_id = {s["id"]: s for s in state["stations"]}
        assert by_id["bloomsbury"]["provenance"]["state"] == "synthetic_demo"
        assert "not evidence" in by_id["bloomsbury"]["provenance"]["label"]
        assert by_id["marylebone"]["provenance"]["state"] == "reference_hindcast"
        assert by_id["marylebone"]["provenance"]["commitment_url"].startswith(
            "/commitments/prediction/")
        assert state["integrity"]["scene_rule"]
        assert state["correction_timeline"]["available"] is True
        assert state["correction_timeline"]["tune"]["pairs"] >= 1


def test_scene_sensor_atlas_is_explicit_and_pm10_scores_are_species_specific(temp_db):
    from fastapi.testclient import TestClient
    import main

    uid = "sc:123"
    temp_db.upsert_sensor({
        "uid": uid, "source": "sensor.community", "lat": 52.1, "lon": 5.1,
        "indoor": False, "meta": {"sensor_type": "sds011"},
        "listed_at": "2026-01-01T00:00:00Z"})
    temp_db.upsert_sensor({
        "uid": "sc:unrated", "source": "sensor.community", "lat": 52.4, "lon": 5.4,
        "indoor": False, "meta": {}, "listed_at": "2026-01-01T00:00:00Z"})
    temp_db.upsert_sensor({
        "uid": "sc:invalid", "source": "sensor.community", "lat": 0.0, "lon": 0.0,
        "indoor": False, "meta": {}, "listed_at": "2026-01-01T00:00:00Z"})
    temp_db.upsert_sensor({
        "uid": "sc:indoor", "source": "sensor.community", "lat": 52.5, "lon": 5.5,
        "indoor": True, "meta": {}, "listed_at": "2026-01-01T00:00:00Z"})
    temp_db.upsert_reference_site({
        "code": "NLTEST", "species": "PM10", "name": "Test reference",
        "lat": 52.2, "lon": 5.2, "network": "Luchtmeetnet", "qualifies": True})

    triples = []
    for day in range(8):
        for hour in range(18):
            ts = datetime(2026, 1, 1 + day, hour, tzinfo=timezone.utc).isoformat()
            triples.append((ts, (10.0 + day) * 1.02 + 0.1, 10.0 + day))
    legacy_pm25_style_score = trust.score_triples(triples, species="PM25")
    assert "intercept_within_pm5" in legacy_pm25_style_score["epa_checks"]
    temp_db.save_sensor_audit({
        "uid": uid, "species": "PM10", "reference": "NLTEST",
        "distance_m": 120.0, "sensor_type": "sds011",
        "window_start": "2025-12-01", "window_end": "2025-12-08",
        "sensor_hours": 1, "reference_hours": 1, "paired_hours": 1,
        "score": legacy_pm25_style_score,
        "audited_at": "2025-12-09T00:00:00Z"})
    temp_db.save_sensor_audit({
        "uid": uid, "species": "PM10", "reference": "NLTEST",
        "distance_m": 120.0, "sensor_type": "sds011",
        "window_start": "2026-01-01", "window_end": "2026-01-08",
        "sensor_hours": 144, "reference_hours": 144, "paired_hours": 144,
        "score": legacy_pm25_style_score,
        "audited_at": "2026-01-09T00:00:00Z"})

    with TestClient(main.app) as client:
        state = client.get("/scene-state").json()
        ev = state["sensor_evidence"]
        audit = next(a for a in ev["audits"] if a["uid"] == uid)
        assert audit["evidence_tier"] == "verified"
        assert audit["paired_hours"] == 144
        assert len([a for a in ev["audits"] if a["uid"] == uid and a["species"] == "PM10"]) == 1
        assert audit["action_context"]["threshold_ug_m3"] == 190.0
        assert audit["standard"].startswith("US EPA-style PM10")
        assert "nrmse_le_30pct" in audit["score"]["epa_checks"]
        assert "intercept_within_pm5" not in audit["score"]["epa_checks"]
        assert audit["score"]["rescored_from_stored_daily_points"] is True
        assert audit["appendix_html_url"].startswith("/appendix/sc:123")
        assert "not certification" in ev["audit_note"]
        node_ids = {n["uid"] for n in ev["sensor_nodes"]}
        assert "sc:unrated" in node_ids
        assert "sc:invalid" not in node_ids
        assert "sc:indoor" not in node_ids
        assert ev["counts"]["excluded_indoor"] >= 1

        public = client.get("/sensor-trust?species=PM10").json()
        row = next(a for a in public if a["uid"] == uid)
        assert row["score"]["standard"].startswith("US EPA-style PM10")
        assert "intercept_within_pm5" not in row["score"]["epa_checks"]

        appendix = client.get(f"/appendix/{uid}?species=PM10").json()
        assert appendix["score"]["standard"].startswith("US EPA-style PM10")
        assert "intercept_within_pm5" not in appendix["score"]["epa_checks"]
        assert appendix["integrity"]["scene_url"].startswith("/proof-of-air?mode=atlas")
        assert "subject=sc%3A123" in appendix["integrity"]["scene_url"]
        appendix_html = client.get(f"/appendix/{uid}?species=PM10&format=html").text
        assert "transparently recomputes the species-specific target checks" in appendix_html
        assert "Visual evidence scene" in appendix_html


def test_proof_route_is_canonical_and_scene_redirects(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        proof = client.get("/proof-of-air")
        assert proof.status_code == 200
        assert "Proof of Air" in proof.text
        legacy = client.get("/scene?mode=atlas&species=PM10", follow_redirects=False)
        assert legacy.status_code == 307
        assert legacy.headers["location"] == "/proof-of-air?mode=atlas&species=PM10"


def test_feed_route_redirects_to_evidence_hub_feed_section(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        legacy = client.get("/feed", follow_redirects=False)
        assert legacy.status_code == 307
        assert legacy.headers["location"] == "/evidence#audit-feed"
        hub = client.get("/evidence")
        assert hub.status_code == 200
        assert 'id="audit-feed"' in hub.text
        assert 'id="feed"' in hub.text
        assert "/sensor-trust?species=PM25" in hub.text
        nav = hub.text.split("<nav")[1].split("</nav>")[0]
        assert 'href="/feed"' not in nav
        assert 'href="/subnet-evidence"' not in nav
