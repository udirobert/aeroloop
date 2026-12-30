"""Locality lookup + nudge capture: honest coverage verdicts, privacy of
exact locations and emails, demand-map aggregation."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _seed_corpus(db):
    """One verified sensor pair in Utrecht; reference-only coverage in London."""
    db.upsert_reference_site({
        "code": "NL10636", "species": "PM25", "name": "Utrecht-Hoogland",
        "lat": 52.10, "lon": 5.10, "network": "RIVM", "qualifies": True,
    })
    db.upsert_reference_site({
        "code": "NL10636", "species": "PM10", "name": "Utrecht-Hoogland",
        "lat": 52.10, "lon": 5.10, "network": "RIVM", "qualifies": True,
    })
    db.upsert_reference_site({
        "code": "AADN0001", "species": "PM25", "name": "London Bloomsbury",
        "lat": 51.52, "lon": -0.12, "network": "LAQN", "qualifies": True,
    })
    db.upsert_sensor({"uid": "sc:58553", "source": "sensor.community",
                      "lat": 52.09, "lon": 5.11, "indoor": 0})
    db.upsert_sensor({"uid": "sc:99999", "source": "sensor.community",
                      "lat": 51.53, "lon": -0.11, "indoor": 0})
    db.save_sensor_audit({
        "uid": "sc:58553", "species": "PM25", "reference": "NL10636",
        "distance_m": 1500.0, "sensor_type": "SDS011",
        "window_start": "2026-12-20", "window_end": "2026-12-21",
        "sensor_hours": 24, "reference_hours": 24, "paired_hours": 24,
        "score": {"mae_raw": 6.0, "mae_corrected": 3.0},
        "audited_at": "2026-12-29T00:00:00Z",
    })


def test_locality_verified_near_audited_sensor(temp_db):
    _seed_corpus(temp_db)
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        r = client.get("/api/locality", params={"lat": 52.10, "lon": 5.10})
        assert r.status_code == 200
        data = r.json()
        assert data["coverage"]["status"] == "verified"
        assert data["audits_nearby"][0]["uid"] == "sc:58553"
        assert data["audits_nearby"][0]["distance_km"] < 2
        assert data["references_nearby"][0]["code"] == "NL10636"


def test_locality_ingredients_when_unverified_sensors_exist(temp_db):
    _seed_corpus(temp_db)
    from fastapi.testclient import TestClient
    import main

    # London: reference + sensor exist, but no audit — must NOT claim verified
    with TestClient(main.app) as client:
        r = client.get("/api/locality", params={"lat": 51.52, "lon": -0.12})
        data = r.json()
        assert data["coverage"]["status"] == "ingredients"
        assert "verified" not in data["coverage"]["summary"].lower().split("exist")[0]


def test_locality_none_in_empty_region(temp_db):
    _seed_corpus(temp_db)
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        # mid-Atlantic: nothing within ingredients range
        r = client.get("/api/locality", params={"lat": 40.0, "lon": -30.0})
        data = r.json()
        assert data["coverage"]["status"] == "none"


def test_locality_rejects_missing_and_invalid_coords(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        assert client.get("/api/locality").status_code == 400
        assert client.get("/api/locality", params={"lat": 95, "lon": 0}).status_code == 400


def test_nudge_capture_and_public_grid_privacy(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        r = client.post("/api/nudges", json={
            "lat": 53.8012, "lon": -1.5491, "place_label": "Leeds",
            "email": "someone@example.org", "context": "construction on our street",
        })
        assert r.status_code == 201
        assert r.json()["total_nudges"] == 1

        client.post("/api/nudges", json={"lat": 53.79, "lon": -1.54})
        grid = client.get("/api/nudges").json()
        assert grid["total"] == 2
        # both nudges fall in the same ~25 km cell → one aggregated cell of 2
        assert len(grid["cells"]) == 1
        cell = grid["cells"][0]
        assert cell["n"] == 2
        # privacy: the public payload never carries emails, labels or exact coords
        blob = str(grid)
        assert "someone@example.org" not in blob
        assert "Leeds" not in blob
        assert "53.8012" not in blob
        assert "construction" not in blob
        # grid coords are coarsened to 0.25-degree multiples
        assert abs(cell["grid_lat"] * 4 - round(cell["grid_lat"] * 4)) < 1e-9


def test_nudge_rejects_invalid_input(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        assert client.post("/api/nudges", json={"lat": 95, "lon": 0}).status_code == 400
        assert client.post("/api/nudges", json={"lat": 52, "lon": 5,
                                                "email": "not-an-email"}).status_code == 400
        # email-free nudges are fine — the click counts either way
        assert client.post("/api/nudges", json={"lat": 52, "lon": 5}).status_code == 201


def test_nearby_page_and_llms_txt_served(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        page = client.get("/nearby")
        assert page.status_code == 200
        assert 'class="topbar"' in page.text
        assert "/api/locality" in page.text
        llms = client.get("/llms.txt")
        assert llms.status_code == 200
        assert "/api/locality" in llms.text
        assert "/api/nudges" in llms.text
