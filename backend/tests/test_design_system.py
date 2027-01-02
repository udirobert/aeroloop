from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME_PATH = ROOT / "frontend" / "index.html"
EAST_PATH = ROOT / "frontend" / "east-africa.html"
SYSTEM_PATH = ROOT / "frontend" / "aeroloop-system.css"
PARTICLES_PATH = ROOT / "frontend" / "aeroloop-particles.js"
EVIDENCE_PATH = ROOT / "frontend" / "east-africa-evidence.html"
SUBNET_PATH = ROOT / "frontend" / "subnet-evidence.html"
SCENE_PATH = ROOT / "frontend" / "scene.html"
SCENE_JS_PATH = ROOT / "frontend" / "scene.js"
THEME_BOOT_PATH = ROOT / "frontend" / "aeroloop-theme-boot.js"


def test_shared_design_system_is_present_and_linked():
    css = SYSTEM_PATH.read_text()
    home = HOME_PATH.read_text()
    east = EAST_PATH.read_text()

    assert "--al-bg" in css
    assert "--al-ink" in css
    assert ".skip {" in css
    assert "background: var(--al-ink);" in css
    assert "padding: 7px 6px; font-size: 11.2px;" in css
    assert "flex: 0 0 100%;" in css
    assert ".brand-sub { display: none; }" not in css
    assert "--al-good-accent" in css
    assert ".topbar" in css
    assert ".navlink" in css
    assert ".panel" in css
    assert ".badge.insufficient" in css
    assert "a:focus-visible" in css
    assert '/static/aeroloop-system.css' in home
    assert '/static/aeroloop-system.css' in east
    assert '/static/aeroloop-system.css' in SUBNET_PATH.read_text()
    assert '/static/aeroloop-theme-boot.js' in home
    assert '/static/aeroloop-theme-boot.js' in east
    assert (ROOT / "frontend" / "aeroloop-theme-boot.js").exists()
    assert PARTICLES_PATH.exists()


def test_home_uses_progressive_disclosure_by_default():
    home = HOME_PATH.read_text()

    engine = next(line for line in home.splitlines() if 'id="foldEngine"' in line and '<details' in line)
    proof = next(line for line in home.splitlines() if 'id="foldProof"' in line and '<details' in line)
    coverage = next(line for line in home.splitlines() if 'id="foldMap"' in line and '<details' in line)
    assert 'id="foldDemo"' not in home  # synthetic London sandbox removed from the public face

    for line in (engine, proof, coverage):
        assert ' open' not in line
    assert 'id="scatterPanel" style="display:none"' in home
    assert 'role="button" tabindex="0" aria-current="false"' in home
    assert 'onMapFold' in home
    assert 'details.fold > .fold-body { display: none;' in home
    assert 'details.fold[open] > .fold-body { display: flex; }' in home
    assert 'function ensureLeaflet()' in home
    assert home.index('id="statBand"') > home.index('id="foldMap"')


def primary_nav(html):
    start = html.index('<nav aria-label="Primary navigation">')
    end = html.index('</nav>', start)
    return html[start:end]


def test_global_navigation_is_stable_across_shell_pages():
    expected_hrefs = ['/', '/nearby', '/evidence', '/proof-of-air']
    pages = {
        'home': HOME_PATH.read_text(),
        'east': EAST_PATH.read_text(),
        'evidence': EVIDENCE_PATH.read_text(),
        'subnet': SUBNET_PATH.read_text(),
    }

    for name, html in pages.items():
        nav = primary_nav(html)
        assert [part.split('"', 1)[0] for part in nav.split('href="')[1:]] == expected_hrefs, name
        assert nav.count('class="nav-full"') == 4
        assert nav.count('class="nav-short"') == 4
        assert '<main id="main">' in html
        assert 'href="#main">Skip to main content</a>' in html
        assert '<button class="theme-toggle" type="button">' in html
        assert 'onclick="toggleDashTheme()"' not in html

    assert 'href="/" aria-label="Audit dashboard" aria-current="page"' in pages['home']
    assert 'class="navlink is-section" href="/evidence"' in pages['east']
    assert 'aria-current="page"' not in primary_nav(pages['east'])
    # subnet page is deliberately out of primary nav (hackathon audience);
    # it must not claim a current nav item
    assert '/subnet-evidence' not in primary_nav(pages['subnet'])
    assert '/feed' not in primary_nav(pages['subnet'])
    assert 'aria-current="page"' not in primary_nav(pages['subnet'])

    evidence_nav = primary_nav(pages['evidence'])
    assert 'class="navlink is-section" href="/evidence"' in evidence_nav
    assert 'aria-current="page"' not in evidence_nav
    assert 'Evidence pack' not in evidence_nav
    assert '<span aria-current="page">Evidence pack</span>' in pages['evidence']
    assert 'class="pack-breadcrumb"' in pages['evidence']
    assert '.series-card header { flex-direction: column' in pages['evidence']
    assert 'class="state-grid" role="group" aria-label="Evidence state summary" tabindex="0"' in pages['east']


def test_shared_theme_contract_is_centralized():
    boot = THEME_BOOT_PATH.read_text()
    assert 'window.__aeroloopTheme' in boot
    assert 'aeroloop:themechange' in boot
    assert 'aria-pressed' in boot
    assert 'aria-label' in boot
    assert 'aeroloop-dash-theme' in boot
    assert 'aeroloop-east-africa-theme' in boot
    assert 'bubbles: true' in boot
    for path in (HOME_PATH, EAST_PATH, EVIDENCE_PATH, SUBNET_PATH):
        html = path.read_text()
        assert '/static/aeroloop-theme-boot.js' in html
        assert 'function initTheme' not in html
        assert 'id="themeToggle"' not in html
        assert 'id="btnDashTheme"' not in html


def test_scene_is_a_deliberate_immersive_proof_experience():
    scene = SCENE_PATH.read_text()
    scene_js = SCENE_JS_PATH.read_text()

    assert '<main class="scene-shell" id="main"' in scene
    assert 'class="scene-exit"' in scene
    assert 'Exit proof' in scene
    assert 'data view →' not in scene
    assert 'The Ghost Over London' not in scene
    assert 'Proof of Air' in scene
    assert 'id="intro"' in scene
    assert 'Play the 60-second proof' in scene
    assert 'id="inspector"' in scene
    assert 'id="auditSplit"' in scene
    assert 'synthetic demo' in scene
    assert 'Trust atlas' in scene
    assert 'PM10 · action lens' in scene
    assert '@media (max-width: 720px)' in scene
    assert '#scrubber input[type=range] { width: 100%; min-width: 0; flex: 1; }' in scene
    assert 'aeroloop-theme' in scene
    assert "|| shared || legacy || 'night'" in scene
    assert "localStorage.setItem('aeroloop-theme'" in scene_js
    assert 'aria-label' in scene_js
    assert 'aria-label="Hour of day"' in scene
    assert 'The Ghost Over London' not in scene_js
    assert 'synthetic demo — not evidence' in scene_js
    assert 'openAuditInspector' in scene_js
    assert 'copy evidence link' in scene_js
    assert '190 µg/m³ PM10 action-level context' in scene_js
    assert 'not a compliance verdict' in scene_js
    assert 'Somewhere over the Atlantic, a ghost drifts east' not in scene_js


def test_home_offers_proof_scene_as_a_lightweight_front_door():
    home = HOME_PATH.read_text()

    assert 'class="proof-scene-cta" href="/proof-of-air"' in home
    assert 'Watch proof happen' in home
    assert 'cinematic evidence field' in home
    assert '<iframe src="/proof-of-air"' not in home
    assert '<iframe src="/scene"' not in home
    assert 'src="/static/scene.js"' not in home
    assert 'function proofSceneUrl' in home
    assert 'Open in Proof of Air' in home
    assert 'CHECKS_PM10' in home
    assert 'nrmse_le_30pct' in home
    assert 'checksForSpecies' in home


def test_deep_dashboard_controls_have_accessible_names():
    home = HOME_PATH.read_text()

    assert '<div class="hero-visual verdict-console" role="group"' in home
    assert '<aside class="hero-visual' not in home
    assert '<label for="trustSubject">Subject</label>' in home
    # the synthetic London demo fold was removed from the public face;
    # its station/strategy/prediction controls with it
    assert '<label for="station">Station</label>' not in home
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


def test_shared_backdrop_is_the_particle_medium():
    """The site's air is live particles — one species in three densities
    (ambient backdrop, hero field, verdict strips). Painted fake air
    (drifting noise shaders, SVG wisps, dot grids) is the old regime and
    must not return."""
    css = SYSTEM_PATH.read_text()
    particles = PARTICLES_PATH.read_text()
    home = HOME_PATH.read_text()
    east = EAST_PATH.read_text()
    evidence = EVIDENCE_PATH.read_text()
    nearby = (ROOT / "frontend" / "nearby.html").read_text()

    # no painted fake air in the system css
    assert 'atmosphere-drift' not in css
    assert 'stroke-linecap' not in css  # the SVG wisps
    assert '.air canvas' in css
    assert 'backdrop-filter: blur(16px)' in css

    # the unified medium: one module, honest physics, accessibility floor
    assert 'window.__aeroloopParticles' in particles
    assert 'anchorStrength' in particles
    assert 'liveTurbulence' in particles
    assert 'prefers-reduced-motion' in particles
    assert 'IntersectionObserver' in particles

    # every surface shares the same air
    for html in (home, east, evidence, nearby):
        assert '/static/aeroloop-particles.js' in html
        assert 'aeroloop-atmosphere.js' not in html
        assert 'aeroloop-proof-particles.js' not in html

    # verdicts are rendered as particle behaviour, not decorative stripes
    assert 'answer-air' in nearby
    assert 'mountAnswerAir' in nearby
    assert '.verdict-panel[data-status=verified]::before' not in nearby
    assert 'linear-gradient(90deg,var(--al-teal)' not in nearby
    # the answer card never calls a sensor verified without its verdict
    assert 'evidence_class' in nearby or 'evidence-class' in nearby or 'eclass' in nearby

