"""Funnel instrumentation: counts only, no IP/UA/email stored or returned.

Design: docs/research/sales-cycle-consultancy-2027-01.md (measure pilot
starts per trigger batch, not visits; no A/B at this traffic level).
"""


def test_funnel_counts_by_event_source_campaign(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        r = client.post("/api/funnel", json={
            "event": "consultancies_view",
            "utm_source": "Outreach-May", "utm_campaign": "S61-Triggers",
        })
        assert r.status_code == 201
        assert r.json()["recorded"] is True

        r = client.post("/api/funnel", json={"event": "pilot_email_click"})
        assert r.status_code == 201

        counts = client.get("/api/funnel").json()
        assert counts["total"] == 2
        by_event = {row["event"]: row for row in counts["events"]}
        assert by_event["consultancies_view"]["n"] == 1
        # source/campaign normalised server-side (lowercase, trimmed)
        assert by_event["consultancies_view"]["utm_source"] == "outreach-may"
        assert by_event["consultancies_view"]["utm_campaign"] == "s61-triggers"
        assert by_event["pilot_email_click"]["utm_source"] == "direct"
        assert by_event["pilot_email_click"]["utm_campaign"] == ""
        # day granularity only — no exact timestamps, no identity fields
        assert len(by_event["consultancies_view"]["day"]) == 10
        for row in counts["events"]:
            assert set(row) == {"event", "utm_source", "utm_campaign", "day", "n"}


def test_funnel_rejects_unknown_event(temp_db):
    from fastapi.testclient import TestClient
    import main

    with TestClient(main.app) as client:
        r = client.post("/api/funnel", json={"event": "page_view_anything"})
        assert r.status_code == 400
        r = client.post("/api/funnel", json={"event": "consultancies_view",
                                              "utm_source": "x" * 500})
        assert r.status_code == 201  # oversized source is truncated, not stored raw
        counts = client.get("/api/funnel").json()
        assert counts["total"] == 1
        assert len(counts["events"][0]["utm_source"]) <= 80
