"""Share-card generation: the verdict travels with the link."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import og_image  # noqa: E402


def _payload(status="unfit", n=7):
    return {
        "subject": {"uid": "sc:test", "species": "PM25"},
        "reference": {"code": "NL1", "name": "X", "network": "luchtmeetnet"},
        "audit": {"window_start": "2026-10-24", "window_end": "2026-10-30"},
        "integrity": {}, "generated_at": "2027-01-02", "payload_sha256": "abc",
        "score": {
            "status": status, "n_days": n,
            "daily": {"bias": -4.2},
            "daily_points": [
                {"day": f"2026-10-{24 + i}", "subject": 2.0, "reference": 6.0,
                 "n_hours": 24}
                for i in range(n)
            ],
        },
    }


def test_cert_headline_facts():
    assert "EVERY DAY READ LOW" in og_image.cert_headline(_payload()["score"])[0]
    fit = _payload(status="fit")["score"]
    assert "TRACKED THE MONITOR" in og_image.cert_headline(fit)[0]
    insuff = _payload(status="insufficient_evidence", n=3)["score"]
    assert "NOT ENOUGH" in og_image.cert_headline(insuff)[0]


def test_card_renders_png():
    png = og_image.render_audit_card_or_none(_payload())
    assert png is not None and png[:4] == b"\x89PNG"
    # a long headline still renders (width-aware sizing path)
    long_payload = _payload(status="insufficient_evidence", n=4)
    assert og_image.render_audit_card_or_none(long_payload) is not None


def test_card_none_for_empty():
    assert og_image.render_audit_card_or_none(None) is None
    assert og_image.render_audit_card_or_none({"score": None}) is None
