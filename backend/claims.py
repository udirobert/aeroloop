"""The public claims register — proof-before-inference applied to the site itself.

Every claim the site makes, its evidence class, its status, and the artifacts
that back it. Rendered at /claims, machine-readable at /api/claims. The test
suite scans rendered pages for strength phrases and fails if a page uses them
beyond what the register supports (tests/test_claims.py).

Evidence classes (docs/design/review-2027-01.md, decision D1):
  retrospective — scored after the measurement window, no split
  forward-split — tuned on earlier rows, scored on later rows that already existed
  pre-truth     — committed before the measurement exists, scored when it arrives
  probe         — exploratory, not a scored verdict
  synthetic     — demo data, never evidence

Statuses: proven / partial / pending / planned / false-if-claimed
"""
from __future__ import annotations

import html
from typing import Any, Dict, List

REGISTER_VERSION = 1

CLAIMS: List[Dict[str, Any]] = [
    {
        "id": "sensor-audits-retrospective",
        "claim": "Low-cost sensors beside reference monitors are audited and given "
                 "fit / drifting / unfit / insufficient-evidence verdicts.",
        "evidence_class": "retrospective",
        "status": "proven",
        "detail": "Raw sensor vs reference, scored after the measurement window closed. "
                  "No correction is applied and there is no train/holdout split — the audit "
                  "measures the sensor as it is. Indicative against US EPA-style 24-h targets, "
                  "not certification.",
        "artifacts": [
            {"label": "Audit console", "url": "/"},
            {"label": "Machine-readable audits", "url": "/sensor-trust"},
            {"label": "Example proof dossier", "url": "/appendix/sc:83819?species=PM25&format=html"},
        ],
    },
    {
        "id": "heldout-correction-scoring",
        "claim": "Corrections are scored on future data the correction never tuned on.",
        "evidence_class": "pre-truth",
        "status": "pending",
        "detail": "This is the subnet mechanism: correction committed before the reference "
                  "measurements exist, scored when they land. NOT yet true of the sensor "
                  "audit corpus — those audits are retrospective and apply no correction. "
                  "First external cohort runs 5–11 January 2027 on testnet; first scored "
                  "rounds expected the week of 12 January as reference archives publish.",
        "artifacts": [
            {"label": "Subnet evidence", "url": "/subnet-evidence"},
        ],
        "checkable_when": "2027-01-12",
    },
    {
        "id": "evidence-anchoring",
        "claim": "Evidence is Merkle-batched and anchored on-chain.",
        "evidence_class": "pre-truth",
        "status": "partial",
        "detail": "The batching pipeline exists and has run once (13 December 2026, 96 leaves, "
                  "OpenTimestamps proof pending at review time). It is not yet a daily cadence — "
                  "the next batch lands with the first scored cohort archive.",
        "artifacts": [],
        "checkable_when": "2027-01-12",
    },
    {
        "id": "network-decentralization",
        "claim": "Corrections come from a decentralized miner network.",
        "evidence_class": "pre-truth",
        "status": "planned",
        "detail": "Testnet pilot: three team-operated reference strategies plus external miners "
                  "joining in cohort 1 (5–11 January 2027). Even then the honest claim is an open "
                  "subnet competition on testnet — not a decentralized network.",
        "artifacts": [
            {"label": "Subnet evidence", "url": "/subnet-evidence"},
        ],
    },
    {
        "id": "negative-results-published",
        "claim": "Losing results are published in full, including corrections that made "
                 "every sensor worse.",
        "evidence_class": "pre-truth",
        "status": "proven",
        "detail": "The December 2026 PM10 correction was frozen publicly before the reference "
                  "measurements existed and lost at every site — published in full.",
        "artifacts": [
            {"label": "The verification report", "url": "/static/pm10-report.html"},
        ],
    },
    {
        "id": "east-africa-forward-split",
        "claim": "In the East Africa pilot, correction fit on the earliest 20% of rows "
                 "improved later rows — a forward split on data that already existed.",
        "evidence_class": "forward-split",
        "status": "proven",
        "detail": "Tuned on the earliest rows, scored on later rows of the same published "
                  "dataset. Stronger than retrospective, weaker than pre-truth: the future "
                  "rows existed when the tuning happened.",
        "artifacts": [
            {"label": "East Africa evidence", "url": "/east-africa"},
        ],
    },
    {
        "id": "uganda-probe",
        "claim": "The Uganda probe: correction helps low-cost sensors there; independence "
                 "is the hard part.",
        "evidence_class": "probe",
        "status": "proven",
        "detail": "Exploratory analysis, not a scored verdict — the probe says what it does "
                  "not know.",
        "artifacts": [
            {"label": "East Africa evidence", "url": "/east-africa"},
        ],
    },
    {
        "id": "model-trust-scoring",
        "claim": "Model corrections are scored continuously against qualifying reference "
                 "monitors (LAQN, RIVM).",
        "evidence_class": "retrospective",
        "status": "proven",
        "detail": "Reference sites qualify empirically (>= 75% of probed hours), never by "
                  "network metadata. Scoring is continuous and retrospective.",
        "artifacts": [
            {"label": "Audit console", "url": "/"},
        ],
    },
    {
        "id": "synthetic-demos-labelled",
        "claim": "Synthetic demo data is always labelled synthetic and never presented "
                 "as measurement.",
        "evidence_class": "synthetic",
        "status": "proven",
        "detail": "Synthetic rows carry source=synthetic in the DB and API; demo surfaces "
                  "label the stand-in ground truth in the UI.",
        "artifacts": [],
    },
    {
        "id": "consultancy-pilot-appendix",
        "claim": "Dust-monitoring consultancies can obtain per-device verification "
                 "appendices for their monitored sites, beginning with a free "
                 "retrospective pilot on published terms.",
        "evidence_class": "retrospective",
        "status": "planned",
        "detail": "The appendix method is the proven retrospective audit "
                  "(sensor-audits-retrospective). No consultancy pilot has run yet: "
                  "the /consultancies page publishes the offer terms (free pilot; "
                  "conversion price agreed before data flows), so this claim is "
                  "planned until a first pilot appendix is delivered to a named "
                  "consultancy. Paid-period corrections, when offered, are labelled "
                  "by their own evidence class on each appendix.",
        "artifacts": [
            {"label": "Consultancies pilot page", "url": "/consultancies"},
            {"label": "Example PM10 appendix", "url": "/appendix/sc:89661?species=PM10&format=html"},
        ],
    },
    {
        "id": "locality-verdicts",
        "claim": "The locality lookup never calls a sensor verified without attaching its "
                 "verdict, never lists distant instruments as local answers, and says "
                 "nothing rather than certify another place's air.",
        "evidence_class": "retrospective",
        "status": "proven",
        "detail": "Audited means checked against a reference monitor; it does not mean fit. "
                  "The empty case stays empty.",
        "artifacts": [
            {"label": "Near you", "url": "/nearby"},
            {"label": "Locality API", "url": "/api/locality?place=Amsterdam"},
        ],
    },
]

# phrases that claim pre-truth strength. If rendered HTML uses them, the claims
# register must back the page with a proven/pending pre-truth claim — enforced
# in tests/test_claims.py. Keep lowercase.
STRENGTH_PHRASES = [
    "scored on future data the correction never tuned on",
    "scored on held-out data it never tuned on",
    "scored on data the correction never tuned on",
    "scored on held-out data<",  # chip markup variant
]

CLASS_LABELS = {
    "retrospective": "Retrospective",
    "forward-split": "Forward-split",
    "pre-truth": "Pre-truth",
    "probe": "Probe",
    "synthetic": "Synthetic",
}

STATUS_LABELS = {
    "proven": "proven",
    "partial": "partial",
    "pending": "pending — evidence not yet landed",
    "planned": "planned — not yet true",
}


def register() -> Dict[str, Any]:
    return {"kind": "aeroloop-claims-register", "version": REGISTER_VERSION,
            "evidence_classes": CLASS_LABELS, "claims": CLAIMS}


# ——— rendered page ———


def _claims_html() -> str:
    reg = register()
    rows = []
    for c in reg["claims"]:
        arts = " · ".join(
            f'<a href="{html.escape(a["url"])}">{html.escape(a["label"])}</a>'
            for a in c.get("artifacts") or []) or '<span style="color:var(--al-faint)">—</span>'
        status_cls = {"proven": "fit", "partial": "drifting", "pending": "insufficient", "planned": "insufficient"}.get(c["status"], "insufficient")
        checkable = (f'<div style="font-size:11px;color:var(--al-faint);margin-top:6px">checkable from {html.escape(c["checkable_when"])}</div>'
                     if c.get("checkable_when") else "")
        rows.append(f'''
      <details class="claim" open>
        <summary>
          <span class="claim-head">
            <span class="stamp2 cls">{html.escape(reg["evidence_classes"].get(c["evidence_class"], c["evidence_class"]))}</span>
            <span class="stamp2 st-{status_cls}">{html.escape(c["status"].split(" ")[0])}</span>
            <span class="claim-text">{html.escape(c["claim"])}</span>
          </span>
        </summary>
        <div class="claim-body">
          <p>{html.escape(c["detail"])}</p>
          <div class="claim-arts">{arts}</div>
          {checkable}
        </div>
      </details>''')
    claims_html = "".join(rows)
    return PAGE_TEMPLATE.replace("%%CLAIMS%%", claims_html).replace("%%VERSION%%", str(reg["version"]))


PAGE_TEMPLATE = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">
<title>Claims register — AeroLoop</title>
<meta name="description" content="Every claim AeroLoop makes, its evidence class, its status, and the artifacts that back it. Proof before inference, applied to this site itself.">
<link rel="stylesheet" href="/static/aeroloop-system.css">
<style>
  main{position:relative;max-width:900px;margin:0 auto;padding:0 24px 72px;font-variant-numeric:tabular-nums}
  h1,h2{font-family:var(--al-serif)}
  .hero{padding:clamp(40px,6vw,64px) 0 clamp(16px,2.5vw,26px)}
  .hero h1{font-size:clamp(32px,4.4vw,48px);line-height:1.02;letter-spacing:-.03em;font-weight:700;margin:0 0 14px;max-width:22ch}
  .lede{color:var(--al-muted);max-width:64ch;font-size:clamp(15px,1.8vw,17px);line-height:1.6;margin:0}
  a{color:var(--al-teal)}
  code{font-family:var(--al-mono);font-size:12px}
  .claim{background:var(--al-surface-strong);border:1px solid var(--al-line);border-radius:var(--al-radius-lg);margin:12px 0;padding:0;box-shadow:var(--al-shadow-soft)}
  .claim summary{cursor:pointer;padding:16px 20px;list-style:none}
  .claim summary::-webkit-details-marker{display:none}
  .claim-head{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
  .claim-text{font-size:15px;font-weight:600;line-height:1.4;flex:1 1 320px}
  .claim-body{padding:0 20px 16px;border-top:1px dashed var(--al-line)}
  .claim-body p{font-size:13.5px;color:var(--al-muted);line-height:1.65;margin:12px 0 8px}
  .claim-arts{font-size:13px}
  .stamp2{font-family:var(--al-mono);font-size:10px;letter-spacing:.08em;text-transform:uppercase;padding:3px 9px;border-radius:999px;border:1px solid var(--al-line);color:var(--al-muted);white-space:nowrap}
  .stamp2.cls{color:var(--al-faint)}
  .stamp2.st-fit{color:var(--al-teal);border-color:var(--al-teal)}
  .stamp2.st-drifting{color:#b7791f;border-color:#b7791f}
  .stamp2.st-insufficient{color:var(--al-faint)}
  .legend{font-size:12px;color:var(--al-muted);margin:14px 0 22px;line-height:1.7;max-width:70ch}
  footer{color:var(--al-faint);font-size:11.5px;margin-top:32px;line-height:1.6}
</style></head>
<body>
<script src="/static/aeroloop-theme-boot.js"></script>
<script src="/static/aeroloop-particles.js" defer></script>
<a class="skip" href="#main">Skip to main content</a>
<header class="topbar"><div class="topbar-inner">
  <a class="brand" href="/" aria-label="AeroLoop home"><span class="brand-mark" aria-hidden="true"></span><span>AeroLoop</span><span class="brand-sub">independent air evidence</span></a>
  <nav aria-label="Primary navigation">
    <a class="navlink" href="/"><span class="nav-full" aria-hidden="true">Dashboard</span><span class="nav-short" aria-hidden="true">Audit</span></a>
    <a class="navlink" href="/nearby"><span class="nav-full" aria-hidden="true">Near you</span><span class="nav-short" aria-hidden="true">Near</span></a>
    <a class="navlink" href="/evidence"><span class="nav-full" aria-hidden="true">Evidence</span><span class="nav-short" aria-hidden="true">Evidence</span></a>
    <a class="navlink" href="/subnet-evidence"><span class="nav-full" aria-hidden="true">Subnet</span><span class="nav-short" aria-hidden="true">Subnet</span></a>
    <a class="navlink" href="/proof-of-air"><span class="nav-full" aria-hidden="true">Proof of Air</span><span class="nav-short" aria-hidden="true">Proof</span></a>
  </nav>
  <button class="theme-toggle" type="button">Light</button>
</div></header>
<main id="main">
<header class="hero">
  <div class="eyebrow">Proof before inference — applied to this site</div>
  <h1>The claims register</h1>
  <p class="lede">Every claim this site makes, the class of evidence behind it, and whether
  that evidence has landed yet. An audit product's own pages are its first audit — this page
  is how ours stays honest, including the claims that are <em>not yet true</em>. Machine-readable
  at <a href="/api/claims"><code>/api/claims</code></a>.</p>
  <div class="legend">
    <b>Evidence classes:</b> Retrospective — scored after the window, no split ·
    Forward-split — tuned on earlier rows, scored on later ones ·
    Pre-truth — committed before the measurement exists ·
    Probe — exploratory · Synthetic — demo, never evidence
  </div>
</header>
%%CLAIMS%%
<footer>
  The test suite scans the rendered site for strength phrases like "scored on future data the
  correction never tuned on" and fails the build where the register does not back them.
  Register version %%VERSION%%.
</footer>
</main>
</body></html>'''


def render_page() -> str:
    """The rendered /claims HTML page."""
    return _claims_html()
