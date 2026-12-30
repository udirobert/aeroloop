# AeroLoop — Architecture

## Modules

- **data_sources.py** — Open-Meteo Air Quality (CAMS PM2.5/NO2) + weather. Ground truth:
  real LAQN (LondonAir) hourly PM2.5 where a site measures it — currently
  **north_kensington (KC1)** only — resolved when the prediction's hour is old
  enough to be ratified (~5-day publication lag, which suits the delayed-truth
  mechanic). Otherwise a deterministic synthetic stand-in keeps the demo loop
  runnable fully offline (md5-seeded, reproducible). The reading's `source`
  says which path ran. Also gridded field fetchers for the scene:
  `fetch_wind_field()` / `fetch_aq_field()` — one multi-coordinate Open-Meteo
  call each, mem-cache → `data/cache/` → labelled synthetic fallback.
- **frontend/aeroloop-system.css + aeroloop-theme-boot.js** — shared design
  primitives: cross-page color/type/spacing tokens, navigation, panels, badges,
  evidence-state treatments, and an early theme bootstrap using the shared
  `aeroloop-theme` preference (with migration from older page-specific keys).
  The shell pages keep one stable destination order — audit dashboard, Uganda
  evidence, subnet evidence, Proof of Air — with compressed mobile labels in a
  visible second navigation row rather than hidden horizontal scrolling, plus
  `aria-current`/section-state rules; document-local navigation (such as the
  evidence-pack contents) is visually secondary to that product navigation.
  The visual language is air-specific rather than generic SaaS chrome: a
  low-power WebGL aerosol field (with CSS/reduced-motion fallbacks), subtle
  wind-stream linework, particulate texture, and translucent instrument panels.
- **frontend/index.html** — Pristine Air dashboard: verdict-first hero with a
  proof-field instrument illustration, pair cards → on-demand scatter proof,
  keyboard-operable audit tiles, sensor passports (`#/sensor/{uid}`),
  certificates (`?certificate=`), and embed badges (`?embed=`). The correction
  engine is narrative progressive disclosure: a plain-language tournament
  outcome, a visual holdout race against the incumbent, a collapsed technical
  scoreboard, and one strategy lineage where rejected branches remain visible.
  The evidence inventory, map, correction engine, verification trail, and demo
  stay closed until requested; Leaflet itself lazy-loads only when the coverage
  map is opened. Light/dark via `?theme=` + toggle. No backend changes; all
  integrity rules hold.
- **frontend/east-africa.html + east-africa-evidence.html** — Uganda public
  evidence and its human-readable evidence pack. `/east-africa` is the narrative
  evidence page; `/east-africa/evidence` turns the machine JSON into a guided
  artifact with metrics, provenance boundaries, source-hash receipts, and a lazy
  structured JSON explorer. The pack is a child of the Uganda evidence section:
  the global nav keeps the Uganda section state while a breadcrumb and compact
  contents links provide document-local wayfinding. Browser address-bar visits
  to the JSON URL redirect there, while `?raw=1` and non-HTML clients keep exact
  machine access.
- **frontend/subnet-evidence.html + aeroloop_subnet/subnet_evidence_template.html** —
  generated Bittensor evidence artifact served through the product route
  `/subnet-evidence`. The template uses the shared shell, navigation, theme,
  atmosphere, skip link and main landmark while retaining the round-by-round
  verified/unverified commitment evidence. Artifact-internal links use explicit
  `/static/...` targets so they still resolve from the product route.
- **frontend/scene.html + scene.js** — **Proof of Air**, the cinematic proof
  layer (vendored three.js, no build step, no CDN; canonical route
  `/proof-of-air`, legacy `/scene` redirects). London mode separates modelled
  claims, reference-evidenced directional errors, and explicitly synthetic demo
  rows; trust-atlas mode exposes city-independent sensor evidence and the PM10
  action-level context without implying compliance. Every inspectable object
  exposes provenance/caveats and a copyable deep link. The scene remains a
  deliberate immersive exception to the shell, with a labelled main landmark,
  explicit exit control, shared theme mapping, and mobile constraints. Scene
  semantics, query parameters, and capture hooks are consolidated in
  [`docs/proof-of-air.md`](proof-of-air.md).
- **tools/bake_city.py** — one-off Overpass bake → `frontend/london-city.json`
  (26k buildings, 10k roads, ~7MB; heights from OSM tags or seeded estimate).
- **prediction.py** — `v1-baseline` (model + humidity correction) and `v2-improved`
  (model + humidity/wind/precip + bias). Params are versioned and agent-editable.
- **evaluation.py** — MAE, RMSE, bias over matched prediction/reading pairs; breakdown by station.
- **agent.py** — self-improvement loop (`/self-improve`) and the correction
  **tournament** (`/tournament`): multiple proposers (SERV Nano, SERV Ultra,
  hosted open-weight models, deterministic heuristic; TabPFN benchmark-only)
  get identical prompt and tune data, are scored on the same hidden holdout
  across rolling windows, with cost/latency/tokens recorded per proposal.
  Accuracy gate = holdout; soundness gate = Reppo peer evaluation.
- **reppo.py** — blind peer-evaluation gate: proposals that pass accuracy are
  scored for physical plausibility (catches quoting test values, overfit).
- **proposers.json** — proposer registry (endpoints, models, SERV on/off).
- **commitments.py** — SHA-256 commit-before-truth hash per prediction at save
  time; `commit_kind` ∈ live / simulated / hindcast (hindcast never claims
  pre-truth). `anchor_daily.py` builds daily Merkle batches → OpenTimestamps
  + Base (`base_anchor.py`); `/anchors/*` endpoints serve proofs. Live
  proposals are appended as leaves after the prediction leaves, so earlier
  published proof paths stay valid. `live_commitment(id)` serves the same
  verification view for a live proposal.
- **live.py** — live tournament: proposers see only stored truth, every
  proposal (params/analysis/prompt hash) is hashed into a canonical payload,
  and resolution scores committed params strictly on pairs stamped after
  `tune_cutoff`. No auto-adoption: accuracy + Reppo gates still decide.
  Failed proposer attempts persist with `commit_hash = NULL` and are never
  presented as commitments.
- **aeroloop_subnet/** — Bittensor correction-subnet scaffold: versioned
  challenge/response schemas, deterministic synthetic replay fixture,
  reference miner, offline validator scoring/evidence harness, async validator
  fan-out client and live-runner evidence writer, optional `btauth/1`
  signed-request verification, and a chain-weight mapping boundary used by
  `chain_round.py`. The fixture is synthetic and never presented as
  measurement. Chain dependencies are isolated in
  `backend/requirements-subnet.txt` because Bittensor 11 currently constrains
  `eth-account` below the version used by the Base anchor path. Testnet
  deployment evidence for NetUID 778 is indexed in
  `docs/bittensor-hackathon.md`.
- **aeroloop_subnet/regime_analysis.py** — offline post-scoring diagnostic
  appendix for reviewed forward rounds. Recomputes committed parametric
  corrections on the revealed holdout, stratifies error by humidity,
  reference-concentration band, and days since tune cutoff, counts
  threshold-event confusion where a trigger is configured, and runs a fixed
  tune-fraction ablation with repository-controlled baseline strategies. It
  refuses to overwrite reports unless asked and never changes scores,
  weights, commitments, or frozen evidence.
- **reference_sites.py** — empirical reference-site qualification. Probes every
  open site × species against the data endpoint (never metadata — it's wrong
  both ways); ≥75% hourly coverage over the window qualifies. Networks:
  `laqn` (default) and `luchtmeetnet` (RIVM, NL; `--network` CLI flag).
- **trust.py** — subject-agnostic trust engine: daily-mean regression vs
  reference, US EPA 24-hr sensor targets (indicative, not certification) +
  AeroLoop drift heuristic → fit / drifting / unfit / insufficient_evidence.
  Species-aware: PM2.5 keeps the absolute RMSE/intercept checks, PM10 uses
  completeness/R²/slope/NRMSE only. Stored audit rows from before the PM10
  species band are transparently rescored from stored daily points when served
  through public sensor-trust, appendix, and scene payloads. Physically invalid negative
  concentrations are dropped and counted (`quality_filter`).
  Subjects: `cams_raw`, `incumbent`.
- **sensors/** — low-cost sensor adapters (listings + readings):
  `breathe_london.py` (400+ Clarity nodes, key-gated, OGL v3 attribution is
  mandatory on anything returning its data; `ScaledValue` = operator-corrected),
  `sensor_community.py` (open, no key; area or whole-country listing),
  `luchtmeetnet.py` (RIVM reference API — used by reference_sites, not a
  low-cost source).
- **colocation.py** — tiers each listed sensor: verified_candidate (≤500 m of a
  qualifying reference), no_reference_nearby, excluded_indoor.
- **sensor_audit.py** — end-to-end sensor-vs-reference audit: pulls
  archive.sensor.community history for each verified_candidate (sub-hourly CSVs
  → UTC hourly means; P1→PM10, P2→PM25), aligns with reference network hours,
  feeds triples to trust.score_triples, persists readings, writes evidence JSON.
- **backfill_audits.py** — resumable audit backfill: re-runs
  `sensor_audit.audit` over non-overlapping historical windows, skipping
  windows already in `sensor_audits` (idempotent; `--force` re-audits).
  Grows the TimeNet corpus — one audit window = one TimeNet record.
- **uganda_mendeley_probe.py** — public-data verification probe for the
  Uganda AirQo/Mendeley dataset. Downloads the small version-1/version-2
  low-cost CSVs and reference CSV in memory, verifies hashes against Mendeley
  metadata, detects duplicate series and coordinate shifts, scores nearby
  low-cost sites against the BAM PM2.5 reference, and runs a fixed chronological
  scale+bias tune/holdout diagnostic. It reports provenance uncertainty instead
  of claiming version 1 is raw.
- **east_africa_snapshot.py** — distils the Uganda probe inputs into the
  small committed public snapshot behind `/east-africa`: daily means, one
  high-overlap hourly window, headline metrics, integrity checks and caveats.
  The large source CSVs remain uncommitted.
- **db.py** — SQLite: predictions (+commitment columns), ground_readings,
  errors, strategies (incl. `-rejected`), tournament_runs/proposals, anchors,
  reference_sites, sensors, sensor_readings, sensor_audits.
- **main.py** — FastAPI: /predict, /ground-truth (LAQN-first), /evaluate,
  /self-improve, /tournament (+/tournament/runs), /tournament/live
  (+commit, /{id}, /{id}/resolve — admin-gated mutations), /demo-day,
  /strategies, /errors, /trust, /reference-sites, /colocation, /sensor-trust,
  /sensors, /overview, /config (basemap tile URL), /map-data (slim aggregate
  for the coverage map), /anchors (+build, upgrade-ots),
  /commitments/prediction/{id}, /commitments/recent,
  /appendix/{uid}?species=&format=json|html (standalone printable
  verification appendix; asserts OGL attribution when the reference is
  Breathe London), /wind-field, /aq-field, /fields-timeline, /scene-state
  (station truth provenance, explicit synthetic/demo separation, correction
  tune/hidden-holdout timeline, and normalized trust-atlas evidence),
  dashboard (/), Uganda evidence (/east-africa and /east-africa/evidence),
  subnet evidence (/subnet-evidence), Proof of Air (/proof-of-air; legacy /scene redirects), /health.
- **connectors/** (repo root) — TimeNet dataset connector
  (`aeroloop/pm-sensor-audit`): exports each audit window as a TimeF record
  (paired low-cost + reference hourly signals, verdict annotations) with
  classification, answer and forecasting tasks for TSLM fine-tuning
  (OpenTSLM hackathon). See `connectors/README.md`.

## Data flow

```
Open-Meteo AQ + Weather  -->  features  -->  predict(strategy, features)  -->  save prediction
                                                                              (no ground truth yet)
ground truth arrives  -->  save reading  -->  matched pair
                                                |
                          tune split  -->  LLM analyses errors, proposes params
                                                |
                          holdout split  -->  score incumbent vs candidate
                                                -->  keep (vN) or reject (vN-rejected)
```

## Scientific constraints honoured

- CAMS/Open-Meteo output is a **model forecast**, never a measurement.
- Ground readings are **local**, not neighbourhood-representative.
- Interpolated/estimated values are never presented as measurements.
- The holdout split is never touched by the tuning/analysis step — the agent only
  "learns" on the tune split; the holdout decides keep/reject.
- If the agent does not improve, it reports that honestly (`<v>-rejected` stays
  in the strategies table).
- `model_used` and `params_source` in every report record exactly which model
  (or fallback) produced each strategy.

## Trade-offs

- SQLite over PostGIS for v1 (speed of build). Migrate to Postgres+PostGIS for spatial queries.
- Synthetic ground readings for the offline demo loop; swap in DEFRA AURN for production.
- Open-weight reasoning via an endpoint chain, tried in order and reported per
  run: hosted Gemma (`google/gemma-3-27b-it` on Hugging Face's OpenAI-compatible
  router) → second hosted Gemma (OpenRouter) → local Ollama (`nemotron-mini`,
  fully offline). `model_used`/`params_source` record which path produced each
  strategy.
- **TabPFN challenger** (Prior Labs): when `TABPFN_ACCESS_TOKEN` is set, a
  tabpfn-client regressor is trained on the tune split and scored on the same
  holdout. If it beats both candidates it is recorded as a `vN-tabpfn` strategy
  (audit-only for now — live prediction still uses the parametric incumbent).
- No torch/sklearn locally — the linear strategies are stdlib math and TabPFN
  inference is hosted, so the backend installs in seconds and runs on anything.

## TrueForge harness (Stranger Builds)

Alongside the backend, a second, self-contained self-improvement loop for the
Stranger Builds TrueForge challenge — documented in `history.md`:

- `agent/` — the `pm25-forecaster` TrueForge agent: `agent.json`, its
  `instructions.md`, and `skills/pm25-strategy/SKILL.md`, the playbook the
  agent rewrites itself (the TrueForge analogue of `prediction.py`'s params).
- `evals/` — 8 fixed forecast tasks built from `data/aeroloop.db` matched
  pairs (features + measured ground truth; 2 holdout), plus `evals/hard/` —
  a second, unseen 24-task suite (6/station, 4 holdout) used for the
  generalization experiment (runs 11–13) — and `score.ts`, a deterministic
  port of `evaluation.py`'s error logic (score = 1 − |err|/8).
- `scripts/` — TypeScript driver around `@truefoundry/trueforge-sdk`:
  `configure-model` (registers model providers incl. the organisers' managed
  AI Gateway), `setup`, `run-evals` (one TrueForge session = one run;
  `--tasks-dir` selects the suite), `improve` (the agent rewrites `agent/`,
  committed with `Agent-Session:`), `export-session`, `score`. `runs/` holds
  every run's results, session export and `summary.csv`.
