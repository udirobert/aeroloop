# AeroLoop — agent guide

## Direction (read first)

AeroLoop is **the independent auditor for air-quality data**: it corrects any
sensor or model against reference monitors, proves every correction on held-out
data it never tuned on, has each change peer-verified (Reppo), and keeps an audit
trail including rejected ideas. North star: [`docs/vision.md`](docs/vision.md).
Evidence: [`docs/research/positioning-2026-11.md`](docs/research/positioning-2026-11.md).

When changing product, demo or docs, check the change against the vision:
- First market is UK construction/demolition dust monitoring (PM10, 190 µg/m³
  action level); second is EU operators under Directive 2024/2881. Councils are
  users first, not first buyers.
- Not a sensor company, not a forecast API, not a certification body.
- The Hacktoberfest "ghost" framing and the Stranger Builds/TrueForge harness are
  history; keep them working, but don't lead with them.

## Integrity rules (non-negotiable)

- Never present modelled (CAMS/Open-Meteo) or synthetic values as measurements.
  Synthetic readings stay labelled `synthetic` in the DB and API `source`.
- The holdout split is never used for tuning.
- Rejected strategies are recorded, never deleted.
- Prediction commitments: `committed_at` is self-reported; only the anchor time
  is publicly proven. Never describe `hindcast` or `simulated` rows as pre-truth.
- Comparisons to EU directive uncertainty limits are labelled *indicative* unless
  computed by the formal method; we do not issue MCERTS/CEN classifications.
- Reference sites qualify by probing their data (≥75% of hours), never by LAQN
  metadata, which is wrong in both directions.
- Anything that returns or displays Breathe London data must carry: "Contains
  Breathe London data licensed under the Open Government License v3.0" linking
  https://www.breathelondon.org/ (OGL v3).
- Trust statuses compare against US EPA 24-hour targets and are indicative, not
  certification; the drift flag is an AeroLoop heuristic. PM10 uses the
  species-specific band (completeness, R², slope, NRMSE); do not apply the
  PM2.5-style absolute-RMSE/intercept test to PM10. If a public surface
  transparently recomputes older stored PM10 rows, disclose that recompute and
  the original persisted status.
- In Proof of Air, synthetic demo rows must remain visually and verbally
  separate from reference evidence. Do not merge the 24-hour weather-field
  scrubber with the correction-memory tune/hidden-future split as though they
  are the same time axis. The 190 µg/m³ PM10 action layer is context, not a
  compliance verdict.
- Market numbers in docs must trace to a source in the research report; label
  hypotheses (e.g. pricing) as hypotheses.
- Nudge capture (`/api/nudges`): exact coordinates, place labels and emails stay
  in the private table; public output is counts aggregated to 0.25-degree grid
  cells only. Coverage verdicts (`/api/locality`) must stay honestly three-state —
  never widen the verified radius or soften the empty case to look busier.

## Commands

```bash
# backend (FastAPI)
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && cp ../.env.example .env
uvicorn main:app --reload --port 8000   # dashboard at http://localhost:8000

# lint (config in .ruff.toml) and tests (no network; uses temp DBs)
ruff check backend
cd backend && pip install -r requirements-dev.txt && python -m pytest -q
# On this Mac the shell can flip to Rosetta; if a wheel fails to import, run
# `arch -arm64 .venv/bin/python -m pytest -q`.

# TrueForge harness (Node >= 22.14)
npm install && npm run typecheck

# Bittensor subnet scaffold (isolated deps; do not merge into the main venv yet)
cd backend
uv venv --python 3.14 .venv-subnet
uv pip install --python .venv-subnet/bin/python -r requirements-subnet.txt -r requirements-dev.txt
.venv-subnet/bin/python -m pytest -q tests/test_subnet.py tests/test_forward_round.py tests/test_forward_aggregate.py tests/test_adversarial_matrix.py
.venv-subnet/bin/python -m aeroloop_subnet.local_round --out /tmp/aeroloop-subnet-evidence.json
.venv-subnet/bin/python -m aeroloop_subnet.adversarial_matrix --out /tmp/aeroloop-adversarial-matrix.json
# live fanout runner needs a miner config JSON: [{"id":"m1","url":"http://127.0.0.1:8917"}]
.venv-subnet/bin/python -m aeroloop_subnet.validator_runner --miners /path/miners.json --out /tmp/aeroloop-fanout-evidence.json
# chain-aware round needs miner entries with uid/hotkey/url; add --set-weights only for a permitted validator
.venv-subnet/bin/python -m aeroloop_subnet.chain_round --miners /path/miners-chain.json --netuid 778 --wallet aeroloop-test-owner --validator-hotkey owner --out /tmp/aeroloop-chain-evidence.json
```

Demo loop: `POST /demo-day` (offline, 24h of predictions + delayed truth), then
`POST /tournament` (or the older single-proposer `POST /self-improve`).

Netherlands (Milestone 2b): `python reference_sites.py --network luchtmeetnet
--start ... --end ...` qualifies RIVM sites empirically (set `PROBE_CONCURRENCY=2`
— the public API 429s above that); `python colocation.py --refresh --country NL`
lists sensor.community NL (feed duplicates each sensor ~2× — count unique uids);
`python sensor_audit.py --species PM25|PM10 --start ... --end ... --out
../submission/evidence/<file>.json` scores each verified candidate vs its RIVM
reference. `python backfill_audits.py --species both --weeks N` re-runs that
audit over earlier windows to grow the corpus (resumable — skips audited
windows).

TimeNet: `python connectors/build_pm_sensor_audit.py --replace --describe`
rebuilds the TimeF dataset (`aeroloop/pm-sensor-audit`) from `sensor_audits`
into `connectors/registry/` (gitignored); pair JSONs in `connectors/.cache`
make rebuilds offline. See `connectors/README.md`.

Anchoring: `POST /anchors/build?date=YYYY-MM-DD` (or `python anchor_daily.py`)
builds a day's Merkle batch into `anchors/`, stamps OpenTimestamps and anchors on
Base. Tests and smoke runs must set `ANCHORS_DIR` and `DATABASE_PATH` to temp
paths so nothing lands in the real `anchors/` or `data/`.

Media: video files are never committed (gitignored); demo videos are published
on YouTube and linked from the docs.

`video/` is a separate HyperFrames project with its own `AGENTS.md`.
