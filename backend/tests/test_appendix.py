import hashlib
import json
from datetime import datetime, timedelta, timezone

import trust

UID = "sensor.community:12345"


def _triples(n_days=8):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    out = []
    for d in range(n_days):
        reference = 10.0 + 2.0 * d
        for h in range(18):
            ts = (start + timedelta(days=d, hours=h)).isoformat()
            out.append((ts, reference * 1.02 + 0.1, reference))
    return out


def _seed(db_module, uid=UID, network="luchtmeetnet"):
    db_module.upsert_sensor({
        "uid": uid, "source": "sensor.community", "lat": 52.1, "lon": 4.3,
        "indoor": False, "meta": {"sensor_type": "sds011"},
        "listed_at": "2026-01-01T00:00:00Z",
    })
    ref_code = "NL12345" if uid == UID else "BL99999"
    db_module.upsert_reference_site({
        "code": ref_code, "species": "PM25", "name": "Test reference",
        "lat": 52.0, "lon": 4.4, "network": network, "qualifies": True,
    })
    db_module.save_sensor_audit({
        "uid": uid, "species": "PM25", "reference": ref_code,
        "distance_m": 120, "sensor_type": "sds011",
        "window_start": "2026-01-01", "window_end": "2026-01-08",
        "sensor_hours": 144, "reference_hours": 144, "paired_hours": 144,
        "score": trust.score_triples(_triples()),
        "audited_at": "2026-01-09T00:00:00Z",
    })


def test_appendix_json_is_self_verifying(temp_db, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import main

    monkeypatch.setenv("ANCHORS_DIR", str(tmp_path / "anchors"))
    _seed(temp_db)
    with TestClient(main.app) as client:
        r = client.get(f"/appendix/{UID}?species=PM25")
        assert r.status_code == 200
        p = r.json()
        assert p["kind"] == "aeroloop-verification-appendix"
        assert p["subject"]["uid"] == UID
        assert p["score"]["species"] == "PM25"
        assert p["integrity"]["attribution"] is None

        body = dict(p)
        claimed = body.pop("payload_sha256")
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"))
        assert claimed == hashlib.sha256(canonical.encode()).hexdigest()

        h = client.get(f"/appendix/{UID}?species=PM25&format=html&download=true")
        assert h.status_code == 200
        assert "attachment" in h.headers["content-disposition"]
        assert "Verification appendix" in h.text
        assert "not certification" in h.text.replace("\n", " ")

        assert client.get(f"/appendix/{UID}?species=NO2").status_code == 400
        assert client.get("/appendix/sensor.community:404").status_code == 404


def test_breathe_london_attribution_required(temp_db, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    import main

    monkeypatch.setenv("ANCHORS_DIR", str(tmp_path / "anchors"))
    _seed(temp_db, uid="sensor.community:999", network="Breathe London")
    with TestClient(main.app) as client:
        p = client.get("/appendix/sensor.community:999").json()
        attr = p["integrity"]["attribution"]
        assert attr["text"] == (
            "Contains Breathe London data licensed under the Open "
            "Government License v3.0")
        assert attr["url"] == "https://www.breathelondon.org/"
        h = client.get("/appendix/sensor.community:999?format=html")
        assert "Contains Breathe London data" in h.text
