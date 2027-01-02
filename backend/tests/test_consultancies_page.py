import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE_PATH = ROOT / "frontend" / "consultancies.html"


def test_consultancies_page_content_and_honesty():
    html = PAGE_PATH.read_text()
    # audience-named landing page (docs/research/consultancies-naming-2027-01.md)
    assert "<title>For dust-monitoring consultancies — AeroLoop</title>" in html
    assert 'property="og:image"' in html
    assert 'href="/static/aeroloop-system.css"' in html
    assert '/static/aeroloop-theme-boot.js' in html
    assert '/static/aeroloop-particles.js' in html
    assert 'href="#main">Skip to main content</a>' in html
    # example dossier is the real NL appendix, labelled retrospective, losses shown
    assert "/appendix/sc:89661?species=PM10&amp;format=html" in html
    assert "Retrospective</span>" in html
    assert "67.7" in html and "37.1" in html
    # pilot structure per sales-cycle research: criteria, sponsor, procurement in parallel
    assert "5 working days" in html
    assert "named technical sponsor" in html or "named sponsor" in html
    assert "Procurement runs in parallel" in html
    # direct CTA route (owner-supplied contact, 2027-01-02)
    assert "mailto:hello@persidian.com" in html
    assert "TODO(owner)" not in html
    # funnel instrumentation: UTM source captured into counts + mailto body
    assert 'id="pilot-email"' in html
    assert "/api/funnel" in html
    assert "sendBeacon" in html
    assert "utm_source" in html
    assert "pilot_email_click" in html
    # pilot terms published as offer terms
    assert "£95 / point / month" in html
    assert "Free</span>" in html
    # honesty limits on the page itself
    assert "Not certification" in html
    assert "insufficient evidence" in html
    assert 'href="/claims"' in html and 'href="/llms.txt"' in html
    # no strength phrases (also enforced globally by test_claims.py)
    lowered = html.lower()
    for phrase in ("scored on held-out data", "scored on future data"):
        assert phrase not in lowered


def test_backend_serves_consultancies_route(temp_db):
    from fastapi.testclient import TestClient
    import main

    main_py = (ROOT / "backend" / "main.py").read_text()
    assert '@app.get("/consultancies", response_class=HTMLResponse)' in main_py
    with TestClient(main.app) as client:
        response = client.get("/consultancies")
        assert response.status_code == 200
        assert 'class="topbar"' in response.text
        # 4-item primary nav; this page sits under Evidence, not its own slot
        nav = response.text.split("<nav")[1].split("</nav>")[0]
        assert nav.count('class="navlink') == 4
        assert 'class="navlink is-section" href="/evidence"' in nav
        assert 'href="/consultancies"' not in nav
        assert "£95 / point / month" in response.text


def test_evidence_hub_links_consultancies():
    hub = (ROOT / "frontend" / "evidence.html").read_text()
    assert 'href="/consultancies"' in hub


def test_register_includes_consultancy_claim():
    import claims as claims_mod

    reg = claims_mod.register()
    claim = next(c for c in reg["claims"] if c["id"] == "consultancy-pilot-appendix")
    assert claim["status"] == "planned"
    assert claim["evidence_class"] == "retrospective"
    assert any(a["url"] == "/consultancies" for a in claim["artifacts"])
    # register is machine-readable and surfaces the claim on /api/claims shape
    json.dumps(reg)
