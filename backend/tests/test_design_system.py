from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME_PATH = ROOT / "frontend" / "index.html"
EAST_PATH = ROOT / "frontend" / "east-africa.html"
SYSTEM_PATH = ROOT / "frontend" / "aeroloop-system.css"
ATMOSPHERE_PATH = ROOT / "frontend" / "aeroloop-atmosphere.js"
EVIDENCE_PATH = ROOT / "frontend" / "east-africa-evidence.html"


def test_shared_design_system_is_present_and_linked():
    css = SYSTEM_PATH.read_text()
    home = HOME_PATH.read_text()
    east = EAST_PATH.read_text()

    assert "--al-bg" in css
    assert "--al-ink" in css
    assert "--al-good-accent" in css
    assert ".topbar" in css
    assert ".navlink" in css
    assert ".panel" in css
    assert ".badge.insufficient" in css
    assert "a:focus-visible" in css
    assert '/static/aeroloop-system.css' in home
    assert '/static/aeroloop-system.css' in east
    assert '/static/aeroloop-theme-boot.js' in home
    assert '/static/aeroloop-theme-boot.js' in east
    assert (ROOT / "frontend" / "aeroloop-theme-boot.js").exists()
    assert ATMOSPHERE_PATH.exists()


def test_home_uses_progressive_disclosure_by_default():
    home = HOME_PATH.read_text()

    engine = next(line for line in home.splitlines() if 'id="foldEngine"' in line and '<details' in line)
    proof = next(line for line in home.splitlines() if 'id="foldProof"' in line and '<details' in line)
    demo = next(line for line in home.splitlines() if 'id="foldDemo"' in line and '<details' in line)
    coverage = next(line for line in home.splitlines() if 'id="foldMap"' in line and '<details' in line)

    for line in (engine, proof, demo, coverage):
        assert ' open' not in line
    assert 'id="scatterPanel" style="display:none"' in home
    assert 'role="button" tabindex="0" aria-current="false"' in home
    assert 'onMapFold' in home
    assert 'details.fold > .fold-body { display: none;' in home
    assert 'details.fold[open] > .fold-body { display: flex; }' in home
    assert 'function ensureLeaflet()' in home
    assert home.index('id="statBand"') > home.index('id="foldMap"')


def test_theme_and_navigation_are_consistent_across_pages():
    home = HOME_PATH.read_text()
    east = EAST_PATH.read_text()

    for html in (home, east):
        assert 'aeroloop-theme' in html
        assert 'class="topbar"' in html
        assert 'brand-sub' in html
        assert 'href="/east-africa"' in html

    assert 'aria-current="page" href="/"' in home
    assert 'aria-current="page" href="/east-africa"' in east

def test_deep_dashboard_controls_have_accessible_names():
    home = HOME_PATH.read_text()

    assert '<div class="hero-visual verdict-console" role="group"' in home
    assert '<aside class="hero-visual' not in home
    assert '<label for="trustSubject">Subject</label>' in home
    assert '<label for="station">Station</label>' in home
    assert '<label for="strategy">Strategy</label>' in home
    assert '<label for="commitId">Prediction id</label>' in home
    assert '<th><span class="sr-only">details</span></th>' in home
    assert 'title: `Reference monitor' in home
    assert 'title: `Sensor ${a.uid}' in home
    assert """onkeydown="if(event.key==='Enter'||event.key===' ')""" in home

def test_correction_engine_uses_narrative_progressive_disclosure():
    home = HOME_PATH.read_text()

    assert 'id="engineOutcomeTitle"' in home
    assert 'id="raceBoard"' in home
    assert 'class="technical-board"' in home
    assert 'class="strategy-timeline" id="strategies"' in home
    assert 'function renderRaceBoard' in home
    assert 'function renderEngineOutcome' in home
    assert '.window-tick.win' in home
    assert 'id="ghostGrid"' not in home


def test_shared_backdrop_uses_air_specific_visual_language():
    css = SYSTEM_PATH.read_text()
    atmosphere = ATMOSPHERE_PATH.read_text()
    home = HOME_PATH.read_text()
    east = EAST_PATH.read_text()
    evidence = EVIDENCE_PATH.read_text()

    assert 'atmosphere-drift' in css
    assert 'data:image/svg+xml' in css
    assert 'repeating-linear-gradient' not in css
    assert 'backdrop-filter: blur(16px)' in css
    assert '.air canvas' in css
    assert 'window.__aeroloopAtmosphere' in atmosphere
    assert 'getContext(\'webgl\'' in atmosphere or 'getContext("webgl"' in atmosphere
    assert 'prefers-reduced-motion' in atmosphere
    assert 'powerPreference: \'low-power\'' in atmosphere or 'powerPreference: "low-power"' in atmosphere
    for html in (home, east, evidence):
        assert '/static/aeroloop-atmosphere.js' in html

