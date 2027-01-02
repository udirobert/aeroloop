# AeroLoop — the independent auditor for air-quality data

Cheap air-quality data is everywhere; trusted air-quality data is not. Sensors
drift, vendors calibrate their own hardware, and the people who need the data
most can't verify it. **AeroLoop is the referee**: it scores sensors and model
fields against reference monitors, proves every correction on held-out data it
never tuned on, and keeps a verifiable audit trail — rejected ideas included.

It is location-agnostic: any sensor source, any reference network, the same
trust engine. Live today: London (LAQN) and the Netherlands (RIVM Luchtmeetnet
× sensor.community), with 22 sensor-vs-reference pairs scored.

Public instance: **https://aeroloop.fly.dev/** (Fly.io; London region, single
machine, SQLite + anchors on a volume — runbook in
[`docs/deployment.md`](docs/deployment.md)).

## Quick start

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000` — the audit dashboard: verdict-first
sensor↔reference audit cards with held-out proof, a coverage map, per-sensor
passports (`#/sensor/{uid}`), printable certificates (`?certificate={uid}`),
embed badges (`?embed={uid}`), the correction tournament with rejected ideas
preserved, and the anchor proof trail. From there, **Watch proof happen** opens
`/proof-of-air`, the cinematic evidence scene: modelled claims, delayed
reference truth, trust-atlas audits, and the PM10 action-level context made
spatial and inspectable. A ①②③ guided tour pill walks first-timers from pair →
proof → tournament. `POST /demo-day` simulates a day of predictions fully
offline (kept explicitly synthetic); `POST /tournament` runs the multi-proposer
correction tournament. The Uganda evidence probe's HTML pages retired
2027-01-02 (URLs redirect to the Uganda card on `/evidence`); its
machine-readable bundle stays at `/static/east-africa-evidence.json`.
`/consultancies` is the pilot-arrangement page for dust-monitoring
consultancies (not in primary nav).

## What it does

- **Audits sensors against references.** Co-located low-cost sensors are
  scored against official reference monitors on 24-hour means (indicative EPA
  comparison, not certification), with a drift heuristic on top.
- **Runs a correction tournament.** Proposers — small open-weight models,
  hosted models, a deterministic heuristic, a tabular benchmark — get the same
  prompt and tune data and must beat the incumbent on a chronological holdout;
  qualifying proposals get a blind peer soundness review.
- **Proves its history.** Every prediction is SHA-256 committed at save;
  daily Merkle roots anchor to OpenTimestamps and Base. Anyone can verify.
- **Commits tournament proposals before their truth.** `POST
  /tournament/live/commit` hashes each proposal into the same daily Merkle
  batch, then scores it only on pairs stamped after the tune cutoff — no
  post-hoc tuning, no auto-adoption.
- **Hands out proof sheets.** `GET /appendix/{uid}?species=PM10&format=html`
  renders one device's audit as a printable verification appendix (JSON with
  a self-check `payload_sha256`).

## Bittensor hackathon subnet

For the 2026 Bittensor Global Hackathon, AeroLoop is being entered in **Track 1:
Build a Subnet** as a correction/validation subnet for environmental sensor
series. The subnet is live on Bittensor testnet as **NetUID `778`**.

The [PM10 verification report](frontend/pm10-report.html) compares the raw
readings and a standalone median-offset baseline at three Dutch sites.
It includes hourly CSVs and a separate [miner leaderboard](frontend/pm10-report.html#leaderboard).
This is a historical replay, not evidence of performance at a UK construction
site. See the [reproduction and review steps](docs/bittensor-validator-ops.md#report-and-leaderboard).

Try the [six-case CPU challenge](docs/bittensor-miner-quickstart.md#try-the-six-practice-cases)
without a wallet or test TAO. The starter improved PM2.5 at all three sites
but worsened PM10 at all three in the historical replay. Can your strategy
beat the raw sensor?

Current testnet proof:

- subnet registration extrinsic `8734919-0006`; activation `8734920-0006`;
- validator UID `0`, miner-a UID `1`, miner-b UID `2`, miner-c UID `3`;
- signed `btauth/1` validator fan-out to public miner endpoints;
- first scoring round produced UID weights `1: 0.66666667`, `2: 0.33333333`;
  weight commit extrinsic `8735228-0006`; post-reveal chain row confirmed as
  validator `0` → UID `1: 0.66667006`, UID `2: 0.33332994` (u16 quantization);
- incentive mechanism v0.3 now specifies zero-improvement behavior, median
  improvement across chronological holdout windows, exact and near-duplicate
  grouping, deterministic duplicate-winner selection, and a small
  validator-measured latency multiplier;
- stable authenticated miners now run on Fly.io at dedicated IPv4
  `137.66.7.96`: miner-a on port `8918`, miner-b on port `8919`, miner-c on
  port `8920`; stable axon updates `8738908-0006`, `8738910-0006`, and
  `8741952-0006`;
- first stable-infrastructure incentive v0.2 round produced UID weights
  `1: 0.66645332`, `2: 0.33354668`; weight commit extrinsic `8738913-0006`;
- first real measurement incentive v0.3 round used sensor.community `sc:89661`
  vs RIVM `NL49680`: 128 tune rows, 65 held-out rows, incumbent MAE `8.964`,
  miner MAEs `3.366` and `5.807`, UID weights `1: 0.63846733`,
  `2: 0.36153267`; weight commit extrinsic `8739043-0007`; post-reveal chain
  row confirmed as UID `1: 0.63846888`, UID `2: 0.36153112` (u16 quantization);
- a first wave of four forward-looking commit-before-truth rounds is frozen
  for the 2026-12-26 UTC scoring window, covering four PM2.5
  sensor.community/RIVM pairs. Miner responses were frozen before the response
  deadline, and each pretruth SHA-256 was published as a distinct Bittensor
  channel commitment (`8739570-0006`, `8739712-0006`, `8739708-0007`,
  `8739710-0006`) before the holdout window opened;
- a second six-round wave is frozen for the 2026-12-27 UTC scoring window:
  three PM2.5 and three PM10 pairs, all three miners, and real Open-Meteo
  weather covariates. Responses were collected through the registered axons
  before the deadline and anchored on channels 10–15 in blocks `8742063`,
  `8742065`, `8742067`, `8742073`, `8742081`, and `8742083`;
- adversarial incentive evidence now shows exact/near copycats, incumbent
  repetition, poor-holdout responses, malformed commitments, and transport
  failures receiving zero weight, while a slow but valid independent response
  keeps reduced positive weight;
- replay evidence in [`submission/evidence/`](submission/evidence/), especially
  `bittensor-subnet-testnet-round1.json`,
  `bittensor-subnet-testnet-post-reveal-weights.json`,
  `bittensor-subnet-testnet-fly-deployment.json`,
  `bittensor-subnet-testnet-fly-round1.json`,
  `bittensor-subnet-real-local-round1.json`,
  `bittensor-subnet-testnet-real-round1.json`,
  `bittensor-subnet-testnet-real-post-reveal-weights.json`, and
  `bittensor-subnet-incentive-v03-adversarial-matrix.json`; forward-round
  pretruth/anchor artifacts are in [`submission/forward-rounds/`](submission/forward-rounds/)
  and [`submission/forward-rounds-wave2/`](submission/forward-rounds-wave2/);
- the first post-scoring regime/calibration-efficiency diagnostic appendix is
  [`submission/evidence/regime-robustness-wave2-2026-12-29.json`](submission/evidence/regime-robustness-wave2-2026-12-29.json)
  — offline analysis only, with no effect on weights.

The first deployment used ephemeral authenticated ngrok TCP tunnels; those were
replaced with the stable Fly.io deployment above. The shortest judge-oriented
verification path is
[`docs/bittensor-judge-quickstart.md`](docs/bittensor-judge-quickstart.md), and
[`docs/bittensor-miner-quickstart.md`](docs/bittensor-miner-quickstart.md) shows
how to run an independent miner from a fresh clone. Pilot intake is via the
[miner-pilot issue template](.github/ISSUE_TEMPLATE/miner-pilot.md);
operator-side scheduling of frozen waves is in
[`docs/bittensor-validator-ops.md`](docs/bittensor-validator-ops.md).
Details, exact public keys, transaction table, limitations, and the pre-existing
vs new-work disclosure are in
[`docs/bittensor-hackathon.md`](docs/bittensor-hackathon.md).

## Docs

| Doc | What's in it |
|---|---|
| [`docs/vision.md`](docs/vision.md) | North star: market, evidence, roadmap |
| [`docs/east-africa-plan.md`](docs/east-africa-plan.md) | East Africa public page and Uganda dataset-first evidence plan |
| [`docs/architecture.md`](docs/architecture.md) | Modules, data flow, endpoints, integrity rules |
| [`docs/proof-of-air.md`](docs/proof-of-air.md) | Proof of Air scene semantics, deep links, provenance contract, and capture hooks |
| [`docs/verification.md`](docs/verification.md) | Commitment/Merkle/anchor scheme — how to verify a prediction |
| [`docs/bittensor-judge-quickstart.md`](docs/bittensor-judge-quickstart.md) | Shortest judge path: live identities, forward-round hashes, verification commands, proven vs pending claims |
| [`docs/bittensor-hackathon.md`](docs/bittensor-hackathon.md) | 2026 Bittensor Global Hackathon: Track 1 subnet decision, mechanism design, disclosure boundary, critical path |
| [`docs/mozilla-incubator-plan.md`](docs/mozilla-incubator-plan.md) | Mozilla Human-Scale AI application plan |
| [`docs/history.md`](docs/history.md) | Hackathon provenance: Ghost/TrueForge arcs |
| [`docs/research/positioning-2026-11.md`](docs/research/positioning-2026-11.md) | Evidence base (42 sources) |
| [`docs/research/calibration-robustness-2026-12.md`](docs/research/calibration-robustness-2026-12.md) | 2025–2026 calibration/photo/wearable research digest and design implications |
| [`docs/research/singapore-feasibility-2027-01.md`](docs/research/singapore-feasibility-2027-01.md) | Singapore/TLC feasibility probe: NEA regional-only reference + no keyless live SG sensor inventory → partner data is a hard prerequisite |
| [`docs/research/helium-depin-lessons-2027-01.md`](docs/research/helium-depin-lessons-2027-01.md) | Helium/DePIN comparison: pay for verified outcome, publish revenue-to-emissions coverage, sell the proof before tokenising the referee |
| [`docs/research/sales-cycle-consultancy-2027-01.md`](docs/research/sales-cycle-consultancy-2027-01.md) | Sales-cycle evidence for consultancy buyers (Parallel-assisted): trigger-based small-batch outbound, structured pilots, price-anchor-not-rate-card page design |
| [`docs/research/consultancies-naming-2027-01.md`](docs/research/consultancies-naming-2027-01.md) | Why the page is `/consultancies`: audience-named slug, buyer vocabulary ("construction dust monitoring"), and why verification/audit were rejected as slug names |
| [`docs/kaggle-squares-in-squares.md`](docs/kaggle-squares-in-squares.md) | Kaggle plan: Squares in Squares packing optimization (deadline 2027-07-18) — certified-merge + audit-trail pattern applied to geometry |
| [`docs/kite-serv-builder-rewards.md`](docs/kite-serv-builder-rewards.md) | Kite × SERV Builder Rewards evaluation: fit, gaps, smallest honest qualifying slice |
| [`docs/kite-entry-prep.md`](docs/kite-entry-prep.md) | Entry prep: SERV provenance, x402 verify design, post drafts (owner sends) |
| [`docs/deployment.md`](docs/deployment.md) | Fly.io runbook: volume, secrets, admin ops, mainnet switch |
| [`docs/outreach/consultancy-emails.md`](docs/outreach/consultancy-emails.md) | Outreach drafts (consultancies, councils, Breathe London) — owner sends |
| [`docs/outreach/first-batch-2027-01.md`](docs/outreach/first-batch-2027-01.md) | First trigger-based outreach batch: named specialist firms, sequence, UTM convention, deliverability pre-checks — owner sends |
| [`docs/timenet-status.md`](docs/timenet-status.md) | TimeNet/TSLM frozen 2026-12-13; unfreeze criteria |
| [`AGENTS.md`](AGENTS.md) | Agent guide: commands, integrity rules, env vars |

Submissions: [`SUBMISSION-OPENSERV.md`](SUBMISSION-OPENSERV.md) ·
[`SUBMISSION.md`](SUBMISSION.md) · [demo video](https://youtu.be/LqHMPDhwT1o)

## Status

- Public instance live at https://aeroloop.fly.dev/ (Fly.io): dashboard,
  per-device verification appendices, live tournament (mutations admin-gated),
  and the cinematic Proof of Air evidence scene at `/proof-of-air`.
  Primary nav is Dashboard · Near you · Evidence · Proof of Air; the audit
  feed lives inside `/evidence#audit-feed` (`/feed` redirects), and subnet
  evidence stays live at `/subnet-evidence` outside the nav until after the
  January 2027 hackathon. Funnel counts (consultancy page view / pilot email
  click by UTM source) are at `GET /api/funnel` — counts only.
- First real sensor-vs-reference audits done (NL, 1–9 Nov 2026): PM2.5
  4 fit / 3 drifting / 4 unfit. PM10 is now publicly rescored under the
  species-specific target band as 2 fit / 9 unfit (the persisted rows were
  originally scored as 11/11 unfit under the inappropriate PM2.5-style
  absolute targets) — evidence in `submission/evidence/`.
- 22,309-pair model hindcast audited and anchored on Base Sepolia.
- 2026-12-13 batch (96 leaves) anchored on **Base Sepolia and Base mainnet**
  (mainnet tx `0xe2d246ed…7ef4cd`); `existed_by` reports the earliest
  confirmed block time across chains.
- Next: Breathe London sensors (key pending), first outreach sends, open
  tournament. Roadmap in [`docs/vision.md`](docs/vision.md#roadmap).
