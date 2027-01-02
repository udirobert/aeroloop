---
title: "Singapore feasibility: can open data support a co-location audit?"
date: 2027-01-02
mode: probe
evidence: submission/evidence/singapore-feasibility-probe-2027-01-02.json
probe: backend/singapore_probe.py
context: The Liveability Challenge 2027 (Decarbonisation; deadline 12 Feb 2027) exploratory scan, additive to the UK-first roadmap in docs/vision.md.
---

# Singapore feasibility scan — verdict first

**No keyless co-location audit is possible in Singapore today, for two
independent reasons, either of which alone blocks it:**

1. **Reference side:** NEA open data is *regional*, not station-level. The
   lat/lon in the API are `labelLocation` map labels (three regions share
   longitude 103.82), not monitoring-station coordinates. AeroLoop's verified
   tier requires an outdoor sensor within 500 m of a qualifying reference
   *station* (`backend/colocation.py:4`). Label-point distances can never
   establish that tier.
2. **Sensor side:** sensor.community has **zero live outdoor PM sensors in the
   Singapore bounding box** at scan time (see below). PurpleAir and OpenAQ
   both require credentials (403 / 401 unauthenticated).

So a partner is not a nice-to-have for a Singapore pilot — it is a hard
prerequisite, specifically for (a) sensor history with true station or
reference-instrument proximity, and (b) temperature/RH so errors can be
stratified by the tropical humidity regime that is the whole point.

This changes nothing about the UK-first market in `docs/vision.md`. It says
the TLC 2027 entry, if attempted, must be built around a named partner's data,
and a competitive entry is realistically TLC 2028 after a tropical audit
exists. Entry itself is free (deadline 12 Feb 2027, 23:59 GMT+8).

---

## What was probed (2027-01-02)

Reproduce: `cd backend && .venv/bin/python singapore_probe.py --out ../submission/evidence/singapore-feasibility-probe-2027-01-02.json`

### NEA reference data — works, but regional only

- `GET https://api-open.data.gov.sg/v2/real-time/api/pm25?date=YYYY-MM-DD`
  returned 200 with **24 hourly items × 5 regions for 2026-12-26**
  (central/east/north/south/west, 1-hour PM2.5 µg/m³). Historical regional
  CSVs back to 2014/2016 exist on data.gov.sg.
- Unauthenticated calls are **rate-limited (HTTP 429 observed**, "try again in
  10 seconds… sign up for an API key"); the probe backs off and retries.
- `regionMetadata[].labelLocation`: north (1.41803, 103.82), south (1.29587,
  103.82), central (1.35735, 103.82), east (1.35735, 103.94), west (1.35735,
  103.70). These are *label* points for the map — central/north/south sharing
  one longitude is the tell. NEA town-centre region definitions are published
  as prose lists, not station coordinates or polygons.
- Empirical qualification (≥75% of hours, the AeroLoop rule) is possible for
  the five *regional series*. It cannot produce reference *sites*.

### sensor.community — no live Singapore PM inventory

- `GET …/airrohr/v1/filter/country=SG` → `[]` (200, empty), 0 PM rows.
- Area grid (5 centres, 25 km radius, raw rows incl. country field): the only
  live components found are **2 sensor components at one outdoor location in
  Malaysia** (1.58122, 103.73652 — an SPS30 reporting P1/P2 and an SHT30
  reporting temperature/humidity, registered country MY, across the strait).
  **In-SG-bounding-box (1.22–1.48°N, 103.60–104.05°E): 0 outdoor PM2.5 rows,
  0 unique locations.**
- A third-party aggregator (SENSOTO) claims 46 historical sensor.community
  stations / 24 PM stations in Singapore. That conflicts with the live APIs
  today; treat it as cumulative/historical, not currently reporting. Unresolved
  discrepancy — do not cite the 46 figure as live inventory.
- Note the general lesson already in the codebase: listing filters are
  unreliable in both directions (LAQN metadata, NL feed duplicates). Inventory
  by probing, which is what the probe does.

### PurpleAir / OpenAQ — credential-gated

- PurpleAir `GET /v1/sensors` without key → **403**. Their researcher guide:
  API is metered in prepaid points; new accounts start with 1M points (enough
  for a small pilot) — account creation is an owner action, not done here.
- OpenAQ locations without key → **401**.
- Either could plausibly unlock a Singapore sensor inventory (PurpleAir has
  public-map sensors in SG), but neither was verified in this scan, and
  PurpleAir history is one-sensor-per-request billed per row×field.

### AQICN / GAIA — stations exist on the web, bulk access unverified

- AQICN's Singapore station index lists ~13 low-cost stations (GAIA network,
  NUS Healthy & Intelligent Environments Lab feed for "Parc Clematis Outdoor",
  "Awkang Citizen Science" for Hougang, etc.) with street addresses.
- Station pages expose a data-platform API id (e.g. Hougang = A3053104), but
  the public WAQI feed API did not resolve that station keylessly
  (`Unknown station` / wrong-station resolution). Bulk/historical access is
  therefore **unverified** — a feed-owner/partner route, not a proven
  keyless source. AQICN data is also published "unvalidated… may be amended".

### Humidity / temperature (the tropical variable)

- NEA PM2.5 products carry no T/RH. sensor.community stations bundle separate
  T/RH components (the MY location above has an SHT30), and PurpleAir bundles
  T/RH — so humidity-stratified error analysis is feasible *once a partner's
  sensor history is in hand*, and impossible from NEA regional series alone.

---

## What a partner must provide (the data pack)

Same shape as the East Africa plan's ask (`docs/east-africa-plan.md:108`),
adapted to Singapore:

1. Hourly low-cost sensor readings (PM2.5, PM10 if available) + co-located
   T/RH, with timestamps/timezone, for ≥4 weeks spanning varied humidity.
2. Reference truth at a point: either the exact NEA station location the
   sensors were co-located with (NEA's own AQMC low-cost sensor initiative
   uses co-location with the nearest NEA station + 12-month field evaluation —
   that is the template), or a partner-owned reference-grade instrument
   (e.g. BAM) beside the sensors.
3. Sensor metadata: model/firmware, inlet height, indoor/outdoor, maintenance
   and outage flags, calibration state/version.
4. Permission to publish an independent audit (appendix per device, with the
   regional/label caveats removed only where true co-location exists).

Named lead from public data: NUS Healthy & Intelligent Environments Lab
already operates at least one AQICN-listed outdoor PM station in Singapore
(Parc Clematis, Clementi). A university lab or an NEA-AQMC sensor vendor /
construction-dust consultancy are the natural partner shapes; none contacted
yet — outreach is the owner's send, per repo convention.

## Pilot design if a partner lands (TLC-shaped, honest)

- **Track:** Decarbonisation (built-environment / industrial resource
  efficiency), not Cool Earth — unless T/RH auditing for outdoor-worker heat
  exposure becomes the product slice, which is new work.
- **Causal chain to quantify, not assert:** humidity-driven drift →
  false-negative dust events + false-positive stoppages/spraying on
  construction sites → audit catches drift pre-failure → avoided unnecessary
  mitigation (water/energy) and earlier true-exceedance response. KPIs:
  holdout MAE/bias stratified by RH band; % devices flagged drifting; paired-
  hour completeness. Convert mitigations to tCO₂e only with a stated
  counterfactual; otherwise report operational savings honestly.
- **Verdicts:** indicative against Singapore targets (NEA PM2.5 annual
  12 µg/m³, 24-h 37.5 µg/m³), labelled indicative, following the existing
  EU/EPA convention. No certification claims.
- **Timeline:** a partner letter + regional diagnostic is conceivable before
  12 Feb 2027; a verified-tier tropical audit (partner data in hand, ≥4 weeks)
  is a TLC 2028 artefact. Do not backdate either.

## Next steps (owner-gated, in order)

1. Decide track appetite: opportunistic TLC 2027 entry on LOI+diagnostic, or
   TLC 2028 on a completed audit. (Entry is free; a thin entry costs time.)
2. Create a PurpleAir developer API key (owner account action) and re-run an
   SG bounding-box inventory against the live map/API — the one unverified
   public-inventory route left.
3. Draft (don't send yet) partner outreach to 2–3 shapes above, reusing
   `docs/outreach/consultancy-emails.md` patterns. Nothing is sent without
   the owner.

## Sources

- NEA data.gov.sg PM2.5 real-time API + historical regional datasets (probed
  directly; see evidence JSON `sources`).
- sensor.community live filter APIs + archive (probed directly).
- PurpleAir researcher quick guide / API docs (403 unauthenticated, probed).
- OpenAQ API v3 (401 unauthenticated, probed).
- AQICN Singapore station index and Hougang station page (web pages, fetched
  2027-01-02; bulk access unverified).
- SENSOTO Singapore overview (historical counts; conflicts with live APIs).
- NEA AQMC low-cost sensor RFP (2024) — co-location + humidity/temperature
  suitability + 12-month evaluation template.
