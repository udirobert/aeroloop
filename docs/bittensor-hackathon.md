# AeroLoop × 2026 Bittensor Global Hackathon

Working plan of record, written 2026-12-24. This is a time-boxed hackathon
planning document; durable product truth remains in [`vision.md`](vision.md)
and [`architecture.md`](architecture.md).

## Decision

**Enter AeroLoop in Track 1 — Build a Subnet.**

Proposed submission: **AeroLoop Subnet — decentralized validation and
correction of environmental sensor data.**

AeroLoop is the best fit among the current project portfolio because the
existing correction tournament is already miner/validator-shaped:

- proposers compete to produce better corrections;
- a neutral referee scores them on hidden chronological holdouts;
- proposals can be committed before the reference truth exists;
- rejected attempts remain in the audit trail;
- the output is a buyer-facing verification artifact, not a generic AI demo.

Track 1 requires a live subnet on Bittensor testnet and a Testnet NetUID. That
is the critical path, ahead of product polish.

## One-entry constraint

HackQuest rules allow each participant to join only one team and submit one
project. AeroLoop is the selected entry. VOISSS is documented only as a backup
Track 3 concept in the VOISSS repository; do not split implementation effort
unless AeroLoop is blocked.

## Hackathon facts to design against

- Final submission date: **2027-01-19**. The official HackQuest page says all
  schedules are UTC+8, but is internally inconsistent about the exact final
  time: the schedule table ends LiveSubmission at **15:59 UTC+8 (07:59 UTC)**,
  while the participation rules say rosters lock at **23:59 UTC+8 (15:59
  UTC)**. Plan against the earlier time.
- Checkpoint #3 (Build in Public / Social Media Showcase) runs **2026-12-28
  16:00 UTC+8 through 2027-01-15 15:59 UTC+8 (07:59 UTC)**. Organiser answers in
  the public hackathon channel describe it as brownie points/visibility rather
  than a prize-eligibility gate, but it is worth doing.
- Official schedule checked 2026-12-24 and again 2027-01-02: registration and
  submission are both open until the final deadline. Checkpoint #1 and
  Checkpoint #2 have passed. The public page presents checkpoints as schedule
  milestones but does not state that missing one eliminates eligibility.
- Reward announcement is scheduled for **2027-01-23**; exact time has the same
  UTC+8 ambiguity as the submission deadline.
- Track 1 judging weights incentive design and technical execution heavily:
  incentive mechanism design 30%, technical execution 25%, market relevance
  15%, suitability for Bittensor 10%, scalability/sustainability 10%, and
  go-to-market 10%.
- Pre-existing projects are allowed only with clear disclosure. Judges evaluate
  the new subnet/testnet work built during the hackathon, not the existing
  AeroLoop product as a whole.

## Subnet commodity

The subnet commodity is **verified correction and validation of environmental
sensor series**.

Initial narrow version:

1. Validators issue a bounded correction challenge for a sensor/reference pair
   and time window.
2. Miners return correction parameters or a compact correction program/output.
3. Miners cannot see future reference truth.
4. Validators score committed responses against reference-monitor observations
   that arrive after the challenge cutoff.
5. Scores reward held-out error reduction, physical plausibility, calibration,
   completeness, latency, and cost.
6. The buyer-facing artifact remains the AeroLoop verification appendix: an
   auditable statement of what was corrected, what evidence was used, what was
   rejected, and where the trust boundary sits.

The first implementation should use already-supported PM2.5/PM10 audit data
from the Netherlands and London rather than adding a new geography during the
hackathon.

## Why Bittensor is a real fit here

A centralized referee can run one correction model, but it cannot manufacture
competition among independent correction strategies. Bittensor is relevant
because:

- correction quality has objective delayed ground truth from reference
  monitors;
- many independent model operators can plausibly improve corrections;
- scoring can be repeated across windows and sites rather than relying on a
  single benchmark number;
- commit-before-truth and hidden-holdout scoring make post-hoc tuning visible;
- a subnet creates a market for correction quality rather than a vendor
  claiming its own calibration is good.

This is adjacent to, but distinct from, weather-forecasting subnets: the
commodity is not a forecast. It is evidence about whether sensor data can be
trusted and how it can be corrected near decision thresholds.

## Existing AeroLoop mechanisms to reuse

| Existing piece | Subnet role |
|---|---|
| correction tournament | prototype miner competition |
| hidden chronological holdout | core validator scoring primitive |
| commit-before-truth | anti-post-hoc-tuning primitive |
| Reppo soundness gate | validator-side plausibility check, initially advisory |
| sensor/reference audit data | challenge corpus |
| verification appendix | consumer-facing output |
| rejected strategy archive | transparency and anti-gaming evidence |

Do not present modelled or synthetic values as measurements. Existing AeroLoop
integrity rules still apply unchanged.

## Pre-existing vs new-work boundary

Use this split in the public README and submission form, then keep it current.

**Pre-existing before the hackathon build window:**

- sensor and reference-network ingestion;
- LAQN/Luchtmeetnet qualification and co-location;
- sensor-vs-reference trust scoring;
- correction tournament and hidden-holdout evaluation;
- prediction/proposal commitment and Merkle-anchor infrastructure;
- dashboard, verification appendix, and public AeroLoop instance;
- evidence corpus from London and the Netherlands.

**New hackathon work to build and disclose:**

- Bittensor-native challenge/response protocol;
- miner service wrapping correction strategies;
- validator service issuing challenges, verifying signed requests, scoring
  miners, and setting weights;
- explicit incentive-mechanism documentation and abuse analysis;
- localnet/testnet deployment evidence, including Testnet NetUID;
- multi-miner comparison run and public proof artifacts;
- hackathon demo video and go-to-market pitch.

## Current Bittensor implementation warning

The old `opentensor/bittensor-subnet-template` repository is archived and
targets the removed v10 Axon/Dendrite/Synapse networking stack. Do not copy it
blindly.

Current Bittensor v11 uses plain HTTP plus `bittensor.http_auth` signed
requests. The chain still stores endpoint information and weights, but the
miner/validator application stack is ours to implement:

- miner service: FastAPI or equivalent HTTP server;
- validator client: httpx or equivalent signed fan-out client;
- identity: `bt.http_auth.sign` / `bt.http_auth.verify`;
- endpoint publication: `serve-axon` transaction;
- validator scoring: `SetWeights` intent / `bt.set_weights`;
- chain operations and CLI: unified `bittensor` package / `btcli`.

This is good news for AeroLoop: the backend is already Python/FastAPI-shaped,
so the subnet can be a thin protocol adapter around the evaluation engine
rather than a rewrite.

Current implementation facts, checked 2026-12-24:

- Use Bittensor SDK `11.3.11` initially. Newer `11.3.x` releases exist, but
  this pin is old enough to avoid taking a just-published supply-chain artifact
  during the first build. Upgrade deliberately after checking release notes.
- Keep the subnet environment separate: `backend/requirements-subnet.txt`.
  Bittensor 11.3.11 resolves `eth-account<0.14`, while the existing Base anchor
  path pins `eth-account==0.14.0`; do not force both into one environment until
  that conflict is consciously resolved.
- Testnet chain read succeeded with the pinned CLI. The live subnet registration
  cost observed on testnet was **τ1.000000000** and typical neuron registration
  burn on listed testnet subnets was **τ0.0005**. Both are dynamic chain state;
  always query again before transacting. A dry-run of `register-subnet` on
  2026-12-24 also showed a transaction fee around **τ0.00173**.
- The TaoSwap testnet faucet currently offers **τ2 per claim** for an unsigned
  coldkey, limited to one claim per IP/address/day. A τ2 claim for the AeroLoop
  test wallet succeeded on 2026-12-24; the Discord faucet route was therefore
  not needed.
- Testnet subnet creation is network-rate-limited: `NetworkRateLimit` was 720
  blocks (~2.4 hours), and observed subnets were being created exactly at each
  boundary. To win a contested slot, the registration extrinsic must already be
  in the transaction pool when the first eligible block is authored; submitting
  after observing that block is too late. Preserve the registration-race log
  and transaction receipts as submission evidence once the final NetUID is
  known.
- Canonical v11 commands are `btcli tx register-subnet` and
  `btcli tx start-call`; `btcli subnets create` remains a convenience wrapper.

## Threat model the mechanism must answer

The hackathon implementation does not need to solve every attack, but the
writeup must name how v1 treats each one:

- **post-hoc tuning** — commit responses before future truth exists; score only
  post-cutoff reference pairs;
- **weight copying** — use chain commit-reveal where available and make miner
  rankings move across windows/sites;
- **miner copying** — compare response payloads and correction parameter
  similarity; penalize exact/near duplicates. v0.3 groups exact and close
  parameter vectors, selects one winner by validator-measured latency then
  completion order, and gives non-winners zero credit. This is an anti-copy
  heuristic, not proof of independent invention;
- **data poisoning** — empirically qualify reference sites, filter physically
  impossible values, preserve rejected/suspect rows rather than silently
  repairing them;
- **validator capture** — publish scoring inputs, hashes, code version, and
  evidence bundles so third parties can replay scores;
- **benchmark overfitting** — rotate sites/windows and keep a hidden validation
  slice out of public documentation;
- **oracle substitution** — never treat modelled data as measured reference
  truth; label source and trust boundary in every artifact;
- **griefing/spam** — bounded payload sizes, request signing, per-hotkey rate
  limits, and validator-only challenge access;
- **emissions farming / supply theatre** — the Helium/DePIN failure mode:
  rewards followed self-reported coverage, supply exploded, demand did not,
  and Helium ended Proof-of-Coverage in HIP-149 (Jul 2026) for usage-based
  rewards. v0.3's zero-improvement-zero-weight rule is the structural
  defence; the remaining defence is a paying buyer (see DePIN lessons
  below and `research/helium-depin-lessons-2027-01.md`).

## Incentive mechanism v0.3

Implemented in `backend/aeroloop_subnet/validator.py` and covered by
`backend/tests/test_subnet.py`:

1. **Windowed quality credit** is
   `max(0, median(incumbent_window_mae - miner_window_mae))` across
   chronological holdout windows. Using the median makes an isolated lucky
   window insufficient on its own and reduces single-window overfitting.
2. **Zero improvement receives zero weight**; there is no participation reward.
3. **Invalid, malformed, non-committed, timed-out, or unreachable responses**
   receive zero credit and remain visible in the evidence bundle.
4. **Duplicate detection** uses exact canonical parameter fingerprints plus a
   near-duplicate distance: RMS parameter distance after normalizing each
   dimension by its bounded width. The current threshold is `0.005`, chosen to
   catch epsilon copies without treating the deliberate half-way conservative
   strategy as a duplicate.
5. **Duplicate-group winner** is the lowest validator-measured latency, then
   completion order, then miner id. Non-winners receive zero credit. The rule
   is deliberately explicit and replayable, but it is still only a heuristic:
   it cannot prove independent invention, and network position can affect
   latency.
6. **Latency/cost treatment** is deliberately small. Validator-measured latency
   is recorded and treated as a weak compute-cost proxy; valid credit is
   multiplied by `0.9 + 0.1 * min(1, target_latency / measured_latency)` with a
   one-second target. Latency therefore cannot overwhelm a large correction-
   quality difference. Unmeasured offline replay rows are neutral.
7. **All-zero rounds fail closed** before chain submission: if no miner has
   positive credit, the runner refuses to pay for or publish an all-zero weight
   vector as validator output.
8. Every evidence bundle records the incentive version, rule parameters,
   per-miner MAE, overall improvement, per-window improvements, median quality
   credit, duplicate fields, measured latency, completion order, latency
   multiplier, final credit, and normalized weight.
9. Every bundle also records an `economics` block
   (`aeroloop-subnet-economics-v1`): explicitly recorded buyer revenue
   (0.0 on testnet/local rounds), registration fees and token-emissions
   valuation kept separate and never counted as buyer revenue, plus the
   resulting revenue-to-emissions ratio (null until both sides are
   measured). See DePIN lessons below.

Known v0.3 limitations to address before mainnet-style claims: latency depends
on validator geography as well as miner cost; the median-window rule is robust
but still not a long-horizon EMA or reputation system; and the mechanism does
not yet model explicitly metered inference cost. These limitations should stay
in the submission rather than being smoothed over. v0.3 remains the frozen
pilot rule; the January cohort's v0.5 duplicate-market update is documented
below.

### Calibration-robustness research input — 2026-12-29

A spot-checked digest of 2025–2026 calibration literature is in
[`research/calibration-robustness-2026-12.md`](research/calibration-robustness-2026-12.md).
Its implication for the subnet is not to change the frozen January cohort
midstream. It is to make the post-cohort mechanism harder in the right places:
data-limited calibration, drift after the tune cutoff, high-humidity and
high-concentration regimes, transfer across sensors/sites, threshold-event
performance, and calibrated abstention. Plain fit-this-window MAE is becoming
too easy to commoditize with AutoML.

Before final submission, the cohort evidence should therefore carry an
offline diagnostic appendix covering humidity/concentration regimes, days
since tune cutoff, and threshold-event counts where applicable. Those
diagnostics are evidence, not retroactive weight changes. Any reward-rule
change belongs in a separately versioned incentive mechanism tested on fresh
commit-before-truth rounds.

## DePIN lessons (Helium) — sequencing rule, 2027-01-02

Full comparison in
[`research/helium-depin-lessons-2027-01.md`](research/helium-depin-lessons-2027-01.md).
The binding implications for this subnet:

- **Sell the proof first, tokenise the referee second.** Incentives
  manufacture supply, not demand. No mainnet-emissions scaling claim until
  a buyer has paid a stated price for a verification appendix or verify
  call, and a scored round publishes its revenue-to-emissions coverage
  ratio (Bittensor-wide Nov 2026: ~32% headline, ~17% hard revenue — most
  subnets farm emissions; Helium IoT settled only $17.7K of Data Credits in
  Q3 2026 vs ~$700K carrier mobile offload).
- **Pay for verified outcome, never availability.** v0.3 already does this;
  HIP-149/150 is Helium converging to the same rule, plus a buyer-funded
  dollar floor because token-linked earnings can't be planned against.
  Any future floor is a separately versioned mechanism (see above).
- **Validator independence is still the open hole.** The current validator
  is the project itself: describe the mechanism honestly as open
  competition with replayable scoring under a single operator, not
  decentralised trust, until independent validators run it.
- **No sensor-host incentive in this commodity.** Subjects already exist
  at sunk cost; keeping sensors alive/sited/co-located is a partnership
  problem (see Singapore feasibility scan), not a miner problem.

## Implementation plan

### Phase 0 — operational unblocking (now)

- [x] Register for the hackathon on HackQuest.
- [ ] Confirm whether checkpoint submissions affect feedback/visibility with
      HackQuest/Federation; the public page does not state an eligibility
      elimination rule.
- [x] Obtain testnet TAO. The TaoSwap unsigned-coldkey path delivered τ2 on
      2026-12-24; the Discord route was not needed.
- [x] Create fresh testnet-only wallets. The `aeroloop-test-owner` wallet has a
      passwordless testnet coldkey and hotkeys; key files stay outside the repo
      and must not be reused for mainnet.
- [x] Record public wallet addresses and NetUID in docs only after creation;
      never commit secret key material.

### Phase 1 — protocol and offline scoring prototype

- [x] Define versioned challenge and response schemas
      (`backend/aeroloop_subnet/protocol.py`).
- [x] Implement a miner endpoint that accepts a correction challenge and
      returns deterministic correction parameters (`miner.py`); unsigned local
      replay is the default, `btauth/1` is enabled by env config.
- [x] Implement validator-side local scoring against a fixture reference
      window (`validator.py`).
- [x] Add tests for commit-before-truth, hidden-holdout separation, duplicate
      detection, malformed responses, transport failure preservation, and
      empty/insufficient-evidence handling (`backend/tests/test_subnet.py`).
- [x] Produce a local evidence bundle that a judge can replay without chain
      access (`submission/evidence/bittensor-subnet-local-round1.json`).

### Phase 2 — Bittensor chain integration

- [x] Pin the initial `bittensor` package version (`11.3.11`) in an isolated
      subnet environment.
- [x] Implement `btauth/1` signed HTTP verification on the miner and prove it
      with temporary test keys: signed validator request passes, unsigned
      request returns 401.
- [x] Implement signed validator fan-out with httpx; the signer seam is
      `btauth_header_factory`, and offline tests cover concurrent fan-out.
- [x] Add a validator runner that persists per-round evidence bundles from
      live HTTP fan-out (`validator_runner.py`); first localhost artifact is
      `submission/evidence/bittensor-subnet-live-fanout-round1.json`.
- [x] Publish miner endpoint metadata on testnet.
- [x] Register miner and validator hotkeys on testnet.
- [x] Specify and test the duplicate/tie-break rule, cost/latency treatment,
      and zero-improvement behavior as part of incentive mechanism v0.3.
- [x] Set weights from replayable scores; because the subnet has commit-reveal
      enabled, the accepted commit and scheduled reveal are the immediate
      readback evidence.
- [x] Reconfirm the v11 transport model against official documentation: plain
      HTTP plus `bt.http_auth` is intended; the removed v10 networking stack is
      not a compatibility target.
- [x] Publish an adversarial incentive matrix for copycat, zero-improvement,
      malformed, transport-failure, and latency cases.

### Phase 3 — testnet deployment

- [x] Create the subnet on Bittensor testnet.
- [x] Record the NetUID and exact transaction evidence.
- [x] Register at least two miner identities and one validator identity.
- [x] Run one validator scoring round against fixture challenges.
- [x] Publish weights and provide a reproducible verification path.
- [x] Keep the service small: one species, a fixed synthetic challenge corpus,
      one clearly-labelled frozen real measurement fixture, and explicit
      limitations.
- [x] Open a first wave of four forward-looking real measurement rounds,
      collect miner responses before the future scoring window, freeze
      pretruth evidence, and anchor each SHA-256 as a distinct Bittensor
      channel commitment before the response deadline and holdout start.
- [x] Open a second six-round mixed PM2.5/PM10 wave with all three miners and
      real weather covariates, collect every response through chain-validated
      axons before the deadline, and anchor channels 10–15 before the
      2026-12-27 holdout window.
- [x] Implement equal-round-influence multi-round weight aggregation with
      before-truth anchor validation.
- [ ] Score both forward waves after source publication, commit aggregate
      weights, and capture post-reveal evidence. Scheduling runs through the
      restartable SQLite wave scheduler described in
      [`docs/bittensor-validator-ops.md`](bittensor-validator-ops.md):
      `--tick` stages scores for manual review; weight commitment remains a
      separate operator-approved step.

### Phase 4 — submission package

- [x] Open-source README with architecture, setup, security notes, NetUID, and
      pre-existing/new-work disclosure.
- [x] Checkpoint demo video showing challenge → miner responses → validator
      scoring → on-chain weights → verification appendix. Published unlisted as
      <https://youtu.be/V6N_Encld28>; refresh it only if the substantive round
      design improves before final submission.
- [x] Initial go-to-market framing focused first on UK construction/demolition
      dust monitoring, then EU sensor operators under Directive 2024/2881.
- [ ] Final buyer/GTM sharpen-up: make the buyer, pain, budget owner, pricing
      hypothesis, and why-subnet argument legible without reading the whole
      technical evidence trail.
- [ ] Final integrity pass: no synthetic data represented as measurement, no
      unsupported certification claims, no secrets or private keys in the repo.

## Scope cuts

Do not build these during the hackathon unless the core testnet loop is done:

- a new geography or sensor network;
- a general-purpose data marketplace;
- a token or additional chain integration;
- certification-language claims;
- a full replacement of the existing AeroLoop backend;
- VOISSS or other Track 3 work.

## Testnet deployment status — 2026-12-26

**AeroLoop is live on Bittensor testnet as NetUID `778`.**

Public chain identities:

| Role | UID | Hotkey |
|---|---:|---|
| subnet owner / validator | 0 | `5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT` |
| miner-a / heuristic | 1 | `5DtepbkKQHJYeYaLC4T9CRZdFcZn8EP85oT4HshGzR2xgy1G` |
| miner-b / conservative | 2 | `5CJKxZcBG1zjxbPx43bJEBEsHDvumCA89fqm3y9Ls5QvfhkJ` |
| miner-c / adaptive robust | 3 | `5H9d6mpfbRdtHcjLpdG7T3rcPEbd4ZX9mxrHco51KMm6rHXL` |

Owner coldkey (public address only):

`5CJURL6ab…Y3bLm`

Key transaction evidence:

| Action | Testnet extrinsic | Notes |
|---|---|---|
| subnet registration | `8734919-0006` | won the first eligible block after the 720-block network rate-limit window |
| emissions start / activation | `8734920-0006` | `start_call` succeeded |
| validator stake | `8734959-0007` | τ0.003 staked to the owner hotkey; validator permit became active after epoch processing |
| miner-a registration | `8735221-0007` | dynamic burn cost observed before submission: τ0.561230906 |
| miner-b registration | `8735223-0007` | dynamic burn cost observed before submission: τ0.704433067 |
| miner-a axon publication | `8735224-0006` | port `28973`, IPv4 endpoint metadata |
| miner-b axon publication | `8735226-0007` | port `28743`, IPv4 endpoint metadata |
| validator weight commit | `8735228-0006` | accepted; commit-reveal enabled; post-reveal row confirmed after 2026-12-25 04:00:42 UTC |
| miner-a stable axon update | `8738908-0006` | Fly.io dedicated IPv4 `137.66.7.96`, port `8918` |
| miner-b stable axon update | `8738910-0006` | Fly.io dedicated IPv4 `137.66.7.96`, port `8919` |
| miner-c registration | `8741928-0007` | adaptive robust miner registered as UID 3 after the floating burn cost decayed |
| miner-c stable axon publication | `8741952-0006` | Fly.io dedicated IPv4 `137.66.7.96`, port `8920` |
| stable-infrastructure weight commit | `8738913-0006` | incentive v0.2 round through the Fly.io endpoints; timelocked commit accepted |
| real-fixture weight commit | `8739043-0007` | incentive v0.3 round on the frozen sensor.community/RIVM fixture; post-reveal row confirmed after 2026-12-25 16:00:39 UTC |

The first proof used authenticated ngrok TCP tunnels to local FastAPI miners.
Those endpoints were intentionally ephemeral and have now been replaced.

Current stable miner endpoints:

- miner-a: `http://137.66.7.96:8918` — `/health` reports `auth: true`, strategy `heuristic`
- miner-b: `http://137.66.7.96:8919` — `/health` now reports `auth: true`, strategy `seeded-conservative` for the January cohort; frozen wave-1/2 responses remain historical `conservative` evidence
- miner-c: `http://137.66.7.96:8920` — `/health` reports `auth: true`, strategy `robust`

Miner-c is UID 3 and is ready for later waves. It is deliberately **not** part
of the frozen 2026-12-26 wave because that wave's two-miner responses were
already committed before miner-c existed.

2027-01-02 miner-b deployment update: the January cohort seat was redeployed
as `deterministic-seeded-conservative-interpolation-v1` in Fly image
`deployment-01MBB1GFVTD9E4YZ792SP73FF6` so the weight-bearing team seat is not
the exact public conservative implementation. The seed is stored only as a Fly
runtime secret and is not in the repository. This is an operational
anti-copying mitigation, not cryptographic proof of model authorship; future
round responses remain replayable because scoring uses the committed parameter
vectors. Cohort roster validation was hardened at the same time: operator
labels are normalised before comparison, and duplicate UIDs, hotkeys or URLs
are rejected even when labels differ. Deployment and signed synthetic preflight
evidence:
`submission/evidence/bittensor-subnet-testnet-seeded-miner-b-deployment.json`.

### Stable miner infrastructure

The Fly.io replacement is deployed as `aeroloop-subnet-miners` in `iad`:

- `backend/Dockerfile.subnet-miners` builds a small multi-miner image;
- `backend/subnet_miners_entrypoint.sh` runs miner-a on port `8918`, miner-b
  on port `8919`, and miner-c on port `8920` when its hotkey is configured,
  each with its own public hotkey and the validator hotkey as the only trusted
  signed caller;
- `fly.subnet.toml` exposes all three as raw TCP services and keeps one
  shared-cpu 512MB machine running. `flyctl config validate -c fly.subnet.toml`
  passes;
- the initial Fly deploy created a second high-availability machine, but it was
  immediately scaled down to the approved one-machine deployment.

Multiple non-80/443 services require a dedicated IPv4 on Fly.io. The list-price
estimate before any free-plan allowance is approximately **$5.69 per 30 days**:
one always-on shared-cpu-1x/512MB machine at $3.69 plus one dedicated IPv4 at
$2.00, excluding small egress/use variations. The owner explicitly approved
those billable resources before deployment.

Daytona is useful for heavy build/test work but is not the right primary miner
endpoint: its public previews are host-routed HTTP(S) URLs, while Bittensor axon
metadata publishes numeric IP/port endpoints rather than hostnames. Its sandbox
lifecycle is also pause/timeout-oriented unless deliberately configured.

`submission/evidence/bittensor-subnet-testnet-miner-c-deployment.json` captures
miner-c's registration, axon publication, Fly deployment image, health response
and chain-axon validation.
`submission/evidence/bittensor-subnet-testnet-adaptive-miner-c-deployment.json`
captures the later adaptive-weather image digest and a frozen wave-2 response
proving the deployed model string.

### First live round

`chain_round.py` issued a deterministic synthetic correction challenge to both
public miner endpoints over signed `btauth/1` HTTP requests, verified and scored
the responses, mapped the evidence weights to chain UIDs, and submitted weights.

Result:

- UID 1 / miner-a: weight `0.66666667` (MAE `0.0`, exact fixture correction)
- UID 2 / miner-b: weight `0.33333333` (MAE `0.45`, conservative under-correction)
- weight transaction: `8735228-0006`
- miner responses were non-duplicate and their response commitments matched

Because commit-reveal weights are enabled on the subnet, the weight transaction
first appeared as a timelocked commit. After the scheduled reveal, the chain
weight row was read back as validator UID 0 → UID 1 `0.6666700575776688`, UID 2
`0.33332994242233116`; the tiny difference from the decimal evidence weights is
u16 chain quantization. This is mechanism-relevant evidence: commit-reveal is
part of the anti-copying story.

### Real measurement fixture

Alongside the deterministic synthetic fixture, the subnet now has a frozen real
measurement fixture derived from the existing Netherlands audit corpus:

- subject: sensor.community `sc:89661` SDS011 PM2.5 hourly means;
- reference: RIVM Luchtmeetnet station `NL49680` PM2.5 hourly measurements;
- window: 193 contiguous UTC hours from 2026-10-31 23:00 through
  2026-11-08 23:00;
- split: 128 tune rows through 2026-11-06 06:00, then 65 post-cutoff holdout
  rows;
- incumbent: identity/raw-sensor correction (`scale=1`, `bias=0`), so miners
  must demonstrate improvement rather than receive participation credit;
- weather inputs are neutral placeholders because this audit fixture does not
  include aligned weather data; no weather values are imputed or represented as
  measurements.

The subject and reference values are real measurement series. However, because
this is public historical data, it is **not** a secure hidden holdout against a
miner that knows the fixture: it demonstrates real-data scoring shape and
replayability, while production-quality rounds still need future or private
reference windows. That limitation is intentionally explicit in the evidence
bundle rather than hidden.

### Stable-infrastructure incentive v0.2 round

After moving the miners to Fly.io and updating both axons, `chain_round.py` ran
again through the stable endpoints. This is the first round using incentive
v0.2 with validator-measured latency recorded in evidence:

- UID 1 / miner-a: MAE `0.0`, latency `1792 ms`, weight `0.66645332`
- UID 2 / miner-b: MAE `0.45`, latency `1763 ms`, weight `0.33354668`
- weight commit extrinsic: `8738913-0006`
- signed `btauth/1` fan-out succeeded against both dedicated-IP endpoints

The small difference from the original 2/3-vs-1/3 split is intentional: both
responses were slightly above the one-second latency target, so each quality
credit was multiplied by its own small latency factor. Correction quality still
dominated the result. Commit-reveal is enabled, so this is again an accepted
timelocked commit until the reveal window completes.

### Real-fixture incentive v0.3 round

The first stable-infrastructure round on real measurement data used the frozen
sensor.community/RIVM fixture above. The raw-sensor incumbent had holdout MAE
`8.964`; both miners improved materially, and the median-window credit rule
produced the following result:

- UID 1 / miner-a / heuristic: MAE `3.366`, window improvements
  `3.917 / 6.868 / 5.932`, latency `476 ms`, weight `0.63846733`
- UID 2 / miner-b / conservative: MAE `5.807`, window improvements
  `2.259 / 3.811 / 3.359`, latency `493 ms`, weight `0.36153267`
- weight commit extrinsic: `8739043-0007`
- signed `btauth/1` fan-out succeeded against both Fly.io endpoints, and both
  response commitments matched

Because both miners were below the one-second latency target, the latency
multiplier was neutral at this rounding precision; the weight difference came
from correction quality. Commit-reveal is enabled, so the transaction first
appeared as a timelocked commit. After the scheduled reveal, the chain weight
row was read back as validator UID 0 → UID 1 `0.6384688827403453`, UID 2
`0.36153111725965476`; the tiny difference from the decimal evidence weights is
u16 chain quantization/normalization. The public historical fixture caveat
still applies: this proves real-data scoring and end-to-end operation, not a
production-secure hidden holdout.

### Forward-looking commit-before-truth rounds — in progress

`backend/aeroloop_subnet/forward_round.py` now implements the intended
two-phase real measurement round: open a challenge from already-published tune
rows, collect and freeze miner responses before the future scoring window,
anchor the frozen evidence, then score only after the holdout truth becomes
available. The first live wave is mid-flight across **four independent
sensor/reference pairs**, all using the same future scoring window:

| Common field | Value |
|---|---|
| species / sensor type | PM2.5, SDS011 low-cost sensors |
| tune window | 2026-12-18 00:00 through 2026-12-24 23:00 UTC |
| tune rows per round | 165 aligned rows; coverage `0.982143` of 168 expected hours |
| response deadline | 2026-12-25 20:00 UTC |
| scoring/holdout window | 2026-12-26 00:00 through 2026-12-26 23:00 UTC |
| miners | live Fly.io miner-a/heuristic UID 1 and miner-b/conservative UID 2 |

| Round | Subject vs RIVM reference | Response freeze UTC | Channel | Anchor extrinsic | Anchor chain time UTC |
|---|---|---:|---:|---|---|
| `round1` | `sc:89661` vs `NL49680` | 17:13:11 | 0 | `8739570-0006` | 17:17:48 |
| `round2f-sc83819` | `sc:83819` vs `NL50011` | 17:44:39 | 4 | `8739712-0006` | 17:46:12 |
| `round3f-sc58553` | `sc:58553` vs `NL10937` | 17:44:42 | 5 | `8739708-0007` | 17:45:24 |
| `round4f-sc93588` | `sc:93588` vs `NL01493` | 17:44:45 | 6 | `8739710-0006` | 17:45:48 |

Every pretruth bundle in this wave records the current chain-registered Fly.io
endpoints (`137.66.7.96:8918` and `137.66.7.96:8919`) as the miner URLs; no
round in the scoring wave uses the retired ngrok endpoints.
`submission/forward-rounds/chain-axon-validation-2026-12-25.json` reads the
neurons back from chain and shows both configured URLs match the axon metadata
published in blocks `8738908` and `8738910`, before response collection. New
collections can enforce this before fan-out with `collect --verify-chain-axons`.

The forward-round implementation now supports both `pm25_subject` and
`pm10_subject` measurement keys and rejects mixed-species input rows. The wave
above remains PM2.5 because it was frozen before that support landed; a later
wave should include PM10 explicitly because construction/demolition dust
monitoring is the first buyer wedge. The round builder can now also use
`--real-weather`: hourly Open-Meteo archive covariates at the RIVM reference
station's coordinates, with incomplete weather hours excluded rather than
imputed. The current frozen wave still uses neutral weather placeholders; a
later wave should use real weather covariates. The deterministic miners
currently fit scale/bias while freezing weather coefficients, so real weather
is initially evidence/schema hardening rather than a claim that the current
miners exploit those covariates.

The important evidence is timing plus immutability. Each chain commitment is
the raw SHA-256 bytes of that round's `pretruth.json`; every inclusion block is
before both the response deadline and the start of the scoring window. That
proves the exact file containing the challenge timing, miner identities,
response payloads, response hashes, and validator receive-time evidence
existed before the future holdout window opened. It does **not** by itself
prove source data quality or that a miner independently invented its response;
those remain separate parts of the evidence and threat model.

The rounds cannot be scored until the 2026-12-26 window has ended and both the
sensor.community archive and RIVM reference data are available. The archive can
lag real time, so late or sparse publication must fail closed rather than
silently substituting modelled data. The OpenTimestamps receipts for the same
pretruth files are also pending and can be upgraded later as a second,
independent timestamp proof.

Relevant artifacts live in `submission/forward-rounds/`:

- `round.json` — round metadata and timing;
- `pretruth.json` — immutable frozen response bundle;
- `pretruth.json.ots` — pending OpenTimestamps receipt;
- `chain-anchor.json` — Bittensor channel commitment submission, readback,
  inclusion block, timestamp, timing proof, and verification commands;
- `chain-axon-validation-2026-12-25.json` — post-collection chain readback
  proving the configured miner URLs match the published axons;
- `frontend/subnet-evidence.html` — generated static judge page, rebuilt from
  these artifacts rather than hand-edited.

The lifecycle is intentionally one-shot per round directory: `open` refuses to
overwrite an existing `round.json`, and `collect` refuses to overwrite frozen
pretruth evidence. `anchor` is idempotent for the same hash: if the channel
commitment already matches, it verifies and refreshes the local evidence
artifact instead of paying for a duplicate transaction.

Because a Bittensor validator publishes one weight vector, the four rounds
should **not** each overwrite the previous round's weights. After source
publication, score each round locally without chain mutation, then aggregate
them into one weight decision:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.forward_wave \
  --round-dir ../submission/forward-rounds/round1 \
  --round-dir ../submission/forward-rounds/round2f-sc83819 \
  --round-dir ../submission/forward-rounds/round3f-sc58553 \
  --round-dir ../submission/forward-rounds/round4f-sc93588 \
  --miners ../submission/forward-rounds/miners-wave1.json \
  --out ../submission/forward-rounds/aggregate-2026-12-26.json \
  --report-out ../submission/forward-rounds/aggregate-2026-12-26.report.json \
  --max-attempts 8 --retry-delay-seconds 1800
```

`forward_wave.py` scores individual rounds locally without chain mutation,
retries while the sensor/reference archives are still unpublished, refuses to
aggregate an incomplete wave, and only then calls the aggregate validator. If
aggregation fails, the retry report preserves which rounds scored rather than
hiding the operational state behind a generic exception. These commands are
local-only by default; adding `--set-weights --netuid 778` submits the
aggregate weight vector to testnet and is a separate, explicitly
operator-approved chain action, not part of the scoring pass.

The equivalent wave-2 command uses all three registered miners and writes
separate artifacts:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.forward_wave \
  --round-dir ../submission/forward-rounds-wave2/pm10-sc58553 \
  --round-dir ../submission/forward-rounds-wave2/pm10-sc83819 \
  --round-dir ../submission/forward-rounds-wave2/pm10-sc89661 \
  --round-dir ../submission/forward-rounds-wave2/pm25-sc58553 \
  --round-dir ../submission/forward-rounds-wave2/pm25-sc83819 \
  --round-dir ../submission/forward-rounds-wave2/pm25-sc89661 \
  --miners ../submission/forward-rounds-wave2/miners-wave2.json \
  --out ../submission/forward-rounds-wave2/aggregate-2026-12-27.json \
  --report-out ../submission/forward-rounds-wave2/aggregate-2026-12-27.report.json \
  --max-attempts 8 --retry-delay-seconds 1800
```


After scoring, regenerate the public evidence page so the pending banner is
replaced by aggregate weights and chain evidence:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.subnet_evidence_page \
  --repo-root .. --out ../frontend/subnet-evidence.html
```

Then capture the timelocked commit metadata and post-reveal chain row. `--wait`
polls until the revealed row matches the submitted aggregate within chain u16
quantization tolerance, or exits nonzero after the timeout:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.post_reveal \
  --evidence ../submission/forward-rounds/aggregate-2026-12-26.json \
  --out ../submission/forward-rounds/aggregate-2026-12-26-post-reveal.json \
  --netuid 778 --wait --timeout-minutes 360 --poll-seconds 300
```

`forward_aggregate.py` refuses rounds that lack a qualifying before-truth
channel commitment, rechecks each `pretruth.json` hash against the scored
evidence and anchor artifact, treats missing miners as zero for that round,
normalizes positive raw credit within each round, and averages those shares
across rounds. Equal round influence prevents a high-error site from dominating
merely because its error scale is larger. This is still a small two-miner,
one-window wave: it is a mechanism proof, not statistical evidence of broad
correction performance.


### Second mixed-species forward wave — frozen and anchored

A second wave is now frozen in `submission/forward-rounds-wave2/`. It broadens
the mechanism evidence beyond the first wave in three ways:

1. **species breadth:** three PM2.5 rounds and three PM10 rounds, using the
   species-specific `pm25_subject` / `pm10_subject` measurement keys;
2. **miner diversity:** miner-c joins heuristic miner-a and conservative
   miner-b as an adaptive robust weather-aware strategy;
3. **covariate realism:** rows carry hourly Open-Meteo archive humidity, wind
   and precipitation at the RIVM reference-station coordinates rather than
   neutral placeholders. These weather values are exogenous model inputs, not
   pollution-target measurements.

The three sensor.community/RIVM pairs are reused across species:

- `sc:89661` / `NL49680`
- `sc:83819` / `NL50011`
- `sc:58553` / `NL10937`

Each round has 141 aligned tune rows covering `0.979167` of the expected hours
from 2026-12-19 00:00 through 2026-12-24 23:00 UTC. The response deadline is
2026-12-26 20:00 UTC; the future scoring window is 2026-12-27 00:00 through
23:00 UTC. All six collections completed between 01:34:45 and 01:35:53 UTC on
2026-12-26, so every response was frozen more than 18 hours before the deadline.

All 18 miner responses were valid and admissible. Every wave-2 pretruth bundle
embeds fresh chain-axon validation showing that the configured URLs matched
chain-published axons for all three miners at collection time. The model strings
are `deterministic-heuristic-ols-v1`,
`deterministic-conservative-interpolation-v1`, and
`deterministic-adaptive-robust-weather-v1`.

Miner-c's adaptive strategy is deliberately conservative about weather. It fits
scale/bias-only and weather-aware Huber candidates on the earlier tune rows,
uses only the later tune rows to select an interpolation weight, then refits on
all tune rows. It never uses the future holdout. In this wave its final weather
coefficients are nonzero only in the PM10 `sc:58553` response; in the other
five rounds the internal validation step preferred the scale/bias-only or
near-scale/bias-only branch. That behavior is evidence against simply adding
weather terms because they are available: the miner must demonstrate within
the tune split that those terms generalise.

| Directory | Species | Pair | pretruth SHA-256 | Channel | Chain evidence |
|---|---|---|---|---:|---|
| `pm10-sc58553` | PM10 | `sc:58553` / `NL10937` | `a004e733fdc17e10135828cbf10c388f1a201aa44c2e7fd5b39cbfc5211af9f8` | 10 | `8742063-0008` |
| `pm10-sc83819` | PM10 | `sc:83819` / `NL50011` | `9ac1dc6fc28adace7205accef07b7126ae475fdb46570c8a814ff77a425113f4` | 11 | `8742065-0007` |
| `pm10-sc89661` | PM10 | `sc:89661` / `NL49680` | `d8b98f8fc619a66bcb6010bc49afedfe3a96d7fd6436ace327c0e59182706741` | 12 | `8742067-0006` |
| `pm25-sc58553` | PM25 | `sc:58553` / `NL10937` | `8ee63f11783e32cc9c8f4e5c7ff717b6a05342f5a3e95e77824c665634b63cec` | 13 | `8742073-0007` (recovered) |
| `pm25-sc83819` | PM25 | `sc:83819` / `NL50011` | `5007ea09ed2bf33c66cf3a14de228c4db85e0d8b0abe1adefa1f1977f166319f` | 14 | `8742081-0007` |
| `pm25-sc89661` | PM25 | `sc:89661` / `NL49680` | `2ad6371a14e5bfad49e4d1534e4e358b531479b2617bf77444b79cc948ca6d16` | 15 | `8742083-0006` |

Every anchor readback matches the exact SHA-256 of the corresponding immutable
`pretruth.json`, and every inclusion timestamp is before both the response
deadline and holdout start. For `pm25-sc58553`, the first submission succeeded
but the immediate post-submit block-info read hit a transient endpoint timeout;
the later readback artifact therefore records the inclusion block and exact
hash but not the original extrinsic id. The extrinsic id was later recovered
independently: scanning block `8742073` for the `Commitments.set_commitment_to`
call whose decoded target matches the recorded netuid, mechanism, channel,
hotkey and `Raw32` hash, confirmed by `Commitments.Commitment` and
`System.ExtrinsicSuccess` events at index 7, yields `8742073-0007`. That
receipt is stored separately in `chain-recovery.json`; the original
`chain-anchor.json`, `pretruth.json` and `round.json` artifacts are preserved
byte-for-byte (`round.json` still records `extrinsic_id: null`). The anchor
implementation now treats
that block-info lookup as retryable operational metadata rather than losing the
commitment artifact, with a regression test.

`submission/forward-rounds-wave2/wave-manifest.json` summarises the wave,
including miner identities, timing, channels, hashes and the operational caveat
above. Wave 2 remains unscored pending delayed-truth scoring against the
published 2026-12-27 archives; it must not be represented as accuracy evidence
yet.

### Adversarial incentive matrix

`backend/aeroloop_subnet/adversarial_matrix.py` now generates a legible
baseline-vs-case matrix on the deterministic synthetic replay fixture. The
artifact is `submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json`;
the values are synthetic replay data, not measurements.

| Case | Result under incentive v0.3 |
|---|---|
| exact copycat | duplicate penalty; weight `0.0` |
| near copycat | duplicate penalty inside normalized threshold; weight `0.0` |
| incumbent repeat | valid but zero improvement; quality credit and weight `0.0` |
| poor holdout | valid but worse than incumbent; quality credit and weight `0.0` |
| malformed commitment | status `invalid`; weight `0.0` |
| transport failure | status `transport_error`; weight `0.0` |
| slow valid independent response | latency factor `0.92`; reduced positive weight `0.31506849` |

This does not prove the incentive mechanism is immune to copying or validator
collusion. It makes the implemented failure/penalty behavior easy for judges
to inspect and replay, which is the correct near-term evidentiary step.

### Operator stress test (synthetic, not active)

The pair matrix assumes the baseline responds first. The
[nine-case comparison](../submission/evidence/incentive-comparison-v1.json)
asks what happens when that assumption fails. Reproduce from `backend/`:

```bash
.venv-subnet/bin/python -m aeroloop_subnet.incentive_lab
```

These are hypothetical normalised shares, **not** measurements, payouts or
forward scores. The fixture has 12 synthetic test hours in three windows.
The baseline is the unadjusted synthetic input. Operator A normally adds 1.5,
B adds 0.75. Times are simulated, not observations about any miner's location.
The v0.3 column sums each operator's hotkey shares after scoring.

| Scenario | v0.3 | Offline alternative |
|---|---:|---:|
| Control, A's share | 66.67% | 66.67% |
| A takes 5 seconds instead of 200 ms | 64.79% | 66.67% |
| C returns A's exact answer faster, A's share | 0% | 33.33% |
| A enters three different offsets, A's combined share | 83.87% | 66.67% |
| Different rain coefficients on dry hours, A + C | 80% | 66.67% |
| C links two otherwise distinct parameter groups, C's share | 100% | 26% |
| A misses the round | 0% | 0% |
| Nobody improves, total credit | 0 | 0 |
| A improves two windows but worsens overall MAE, A's share | 40% | 0% |

In the last case the reference offset flips from +1.5 to -1.5 for four hours.
A's +2.5 adjustment improves two windows by 0.5 each but worsens the third
by 2.5. Overall MAE rises from 1.5 to 2.0. The published v0.3 rule uses the
median, so this still earns credit. An absent response gets no credit:
A's mean share across the control and missed rounds is 33.33% under both rules.

The offline alternative takes the smaller of positive median-window gain
and positive whole-period gain. Keep only the best result per known operator
(miner ID breaks ties), without a network speed multiplier. In descending
quality order, compare each representative only to group leaders. Group
nearby parameters using the existing threshold or identical predictions at
the scorer's precision. Divide each member's credit by group size before
normalisation. Identical results split one credit budget, not proof of who
invented a strategy. An invalid or missing answer earns nothing.

**Recommendation:** evaluate the whole-period guard first for a future
cohort. Do not adopt the rest without further trials. Even legitimate
strategies can coincide in dry weather. In the bridge case B gets 44% to
A's 30% despite A's lower error. Known ownership prevents stacking credit,
but selecting the best of several entries still offers extra chances and
concealed ownership defeats the cap. A future one-entry policy would need
an agreed roster before collection. No test here establishes resistance to
collusion or validator weight copying. Both frozen waves remain on v0.3.

### Cohort incentive update v0.5 — 2027-01-02

A pre-freeze adversarial review by **Swift Bot Labs** found that
parameter-only duplicate grouping could be evaded with many hotkeys whose
parameters were jittered just past the normalized RMS threshold. Their
many-hotkeys test moved one operator's share from about `0.30` with one hotkey
to `0.73` with five and `0.90` with twenty under the v0.4 rule; our local
reproduction on the six frozen wave-2 rounds measured `0.304`, `0.662` and
`0.877` respectively. The January cohort therefore uses incentive v0.5;
frozen pilot waves remain byte-for-byte v0.3 evidence. Swift Bot Labs approved
public attribution after DM-first disclosure; their independent v0.5 rerun is
separate from this local reproduction.

v0.5 keeps the v0.4 overall-accuracy guard and changes only duplicate handling:

1. duplicate grouping is **non-transitive**: a later response is compared only
   with the first member of each existing group, so a bridge response cannot
   chain distinct endpoints into one group;
2. grouping is behavioural as well as parametric: exact/near parameter vectors
   still group, and responses also group when the RMS difference between their
   corrected holdout predictions is at most `0.25 µg/m³` — small enough to be
   practically indistinguishable for this correction task;
3. zero-quality responses do not suppress nearby positive corrections;
4. each duplicate group receives one fixed pre-latency credit budget equal to
   its best member's quality credit, allocated across members in proportion to
   their own quality credit. Exact copies split credit rather than zeroing the
   slower response;
5. cohort admission allows **one weight-bearing seat per declared operator**.
   miner-b is the AeroLoop team's reference seat and runs a seeded conservative
   variant rather than the exact public implementation; miner-a and miner-c
   remain disclosed team endpoints but are not weight-bearing cohort seats.

Swift Bot Labs then independently reran the many-hotkeys test against core-rule
commit `be57b8b` and main commit `3392108`; they approved publication of these
tables with credit. Full verbatim outputs, source-archive hashes and scope notes
are in
`submission/evidence/bittensor-subnet-incentive-v05-swift-rerun.json`.

Adaptive many-hotkeys replay, best of five output spacings, six wave-2 rounds,
mean owner share over paying rounds:

| operator replaced | 1 hotkey | 2 | 5 | 10 | 20, v0.5 | 20, v0.4 |
|---|---:|---:|---:|---:|---:|---:|
| miner-a | 0.29 | 0.40 | 0.62 | 0.75 | 0.86 | 0.87 |
| miner-b | 0.41 | 0.51 | 0.68 | 0.79 | 0.89 | 0.89 |
| miner-c | 0.30 | 0.38 | 0.58 | 0.76 | 0.87 | 0.87 |

One exact copy of miner-b's answer, mean share over rounds that pay miner-b:

| case | miner-b | copy |
|---|---:|---:|
| no copy | 0.41 | — |
| slower copy, v0.4 | 0.41 | 0.00 |
| faster copy, v0.4 | 0.00 | 0.41 |
| either speed, v0.5 | 0.20–0.21 | 0.19–0.20 |

Bridge protection summary:

| rule | tested honest-miner pairs driven to zero |
|---|---:|
| v0.4 | 14 of 14 |
| v0.5 | 0 of 14 |

These measurements sharpen the interpretation rather than contradict it:
non-transitive behavioural grouping stops the tested zeroing bridge, but the
`0.25 µg/m³` output threshold is not a sybil boundary. The January protection
is reviewed admission with one weight-bearing seat per declared operator;
output-distance grouping remains only a duplicate/convergence heuristic. This
seat rule is enforced before collection and does not depend on output
similarity. Its failure mode is different: concealed common ownership across
nominally distinct operator declarations. Output-distance tuning cannot solve
that identity problem; coldkey/ownership linkage, stake or registration cost
are future open-registration mitigations.

Exact live-output copying of the seeded miner-b seat is additionally limited
because cohort responses are collected before any response evidence is
published and the team endpoints authenticate only trusted validator hotkeys.
A seat holder could still reimplement a public deterministic reference
algorithm in principle; that remains a policy/evidence limitation, not a
cryptographic prevention.

In the same local many-hotkeys replay, the v0.5 operator share stays at
`0.307` with five hotkeys and `0.319` with twenty. Those two numbers are only
for the original just-past-the-old-parameter-threshold jitter; they are not an
upper bound against an attacker that adapts its spacing to the published v0.5
output threshold. This is not proof of sybil resistance: declared operator
identity can be false, and behaviourally distinct copies can still evade
grouping. Those remain explicit limitations for the cohort evidence pack. The
operational mitigation is roster review before collection; the
cryptographic/economic mitigation is future work.

### Frozen waves scored and first operator-approved weight submission — 2026-12-29

Both frozen waves completed the full loop: commit-before-truth, response
collection, archive wait, scoring, aggregation and operator review. Scoring
was performed by the wallet-free GitHub Actions worker; the sensor.community
daily archives lagged midnight UTC by hours and the scheduler's retry design
absorbed that without intervention (wave 1 scored 2026-12-27 08:44 UTC,
wave 2 scored 2026-12-28 18:56 UTC). Every response passed commitment,
duplicate and integrity checks; no disqualifications.

Headline outcomes (23 aligned holdout hours per round, MAE in µg/m³):

- Three of ten rounds paid **zero credit to every miner** because the raw
  sensor was already accurate and every correction made it worse
  (sc:89661 PM2.5 raw 1.08; sc:58553 PM2.5 raw 0.52; sc:58553 PM10 raw 0.88).
  The auditor answer in those rounds is "keep the raw reading".
- Where raw error was large, corrections earned their credit: PM10 at
  sc:89661 fell from 4.79 to 1.21 (miner-a, −75%); PM2.5 at sc:89661 from
  2.89 to 0.47 (miner-a, −84%); PM10 at sc:83819 from 3.63 to 1.39 (miner-c);
  PM2.5 at sc:58553 from 1.59 to 0.51 (miner-b, −68%).
- No miner dominated: wave-1 shares b 0.667 / a 0.333; wave-2 shares
  b 0.390 / c 0.319 / a 0.291. Different miners won different rounds, which is
  what multi-round equal-influence aggregation is for.

After operator review, the wave-2 weight vector was submitted to NetUID 778
as the validator's current assessment (wave 1 was not separately submitted:
the chain holds one weight vector and wave 2 is the more recent, full-roster
decision; combining waves would penalise miner-c for rounds it was never
enrolled in). Transaction `8767765-0006`, zero fee, evidence in
`submission/evidence/forward-wave2-weight-submission-2026-12-29.json`. Because
commit-reveal weights are enabled, the transaction is a timelocked commit
whose revealed chain row is read back after the reveal period. UID weights:
1 → 0.29090547, 2 → 0.39022243, 3 → 0.3188721.

The reviewed score bundles are staged self-contained under
`submission/reviewed-waves/` (frozen inputs copied alongside each
`score.json`); the frozen collection directories remain untouched. The public
leaderboard and PM10 report now show ranked results rather than pending
boards. All participating miners remain team-operated, disclosed on the
leaderboard; no independent operators had joined by scoring time.

### First regime/calibration diagnostic appendix — 2026-12-29

The first post-scoring appendix is
`submission/evidence/regime-robustness-wave2-2026-12-29.json`, generated with
`aeroloop_subnet.regime_analysis` from the reviewed wave-2 bundles. It is not
a rescoring and had no effect on weights. Three cautions are immediate:

- All six rounds were low-concentration relative to the diagnostic bands.
  Every PM10 reference hour was below 50 µg/m³, so there were zero reference
  events at the 190 µg/m³ analysis trigger. Action-level false/missed-alarm
  performance is explicitly `not_evaluated_no_reference_events`.
- No hour had humidity below 60%; most hours were above 80%. These rounds say
  little about dry-air behavior.
- The 24-hour holdout began about two days after tune cutoff, so this wave
  cannot establish a multi-day drift curve. The January cohort is the useful
  test for that dimension.

The fixed tune-fraction ablation is a positive control as well as a
diagnostic: at 100% tune data, the repository-controlled OLS and adaptive
robust-weather baselines reproduce the corresponding committed miner-a and
miner-c holdout MAEs on all six rounds. Lower-data performance is not
monotonic across sites and species, reinforcing that calibration efficiency
must be measured per regime rather than assumed from AutoML results.

### Post-reveal weight readback and submission deadline — 2026-12-29

The wave-2 weight commit revealed and the chain row was read back within
u16 quantization of the evidence weights (`matches: true`): UID 1
0.29090400, UID 2 0.39022401, UID 3 0.31887199 against evidence weights
0.29090547 / 0.39022243 / 0.31887210. Artifact:
`submission/evidence/forward-wave2-post-reveal-weights.json`. This closes
the loop documented for the first live round: frozen rounds, independent
scoring, reviewed aggregate, operator-approved submission, revealed chain
state matching the evidence.

The 2026 Bittensor Global Hackathon submission window closes on
**19 January 2027**. The official page is internally inconsistent about the
exact time: 15:59 UTC+8 (07:59 UTC) in the schedule table versus 23:59 UTC+8
(15:59 UTC) in the participation rules. Use the earlier time as the operating
deadline. The project page shows 100% info complete with the demo video
already linked; the submission form itself (prize tracks, name, project
name, Telegram) is not yet filled. The January 5–11 daily-challenge cohort
would finish scoring around 12 January, inside even the conservative window
with days to spare.

### Protocol-confidence pass — 2026-12-25

The current transport choice was re-checked against the official Bittensor v11
documentation. The v11 migration guide states that `Axon`, `Dendrite`,
`Synapse`, `StreamingSynapse`, and `SubnetsAPI` are gone; applications are
expected to bring their own HTTP server/client, use `bittensor.http_auth` for
hotkey-signed requests, publish endpoints with `serve-axon`, and set weights
through the remaining chain operations. The signed-request guide also makes
clear that validators and miners communicate over plain HTTP and that
`btauth/1` binds method, wire path, exact body hash, nonce, sender hotkey, and
receiver hotkey.

References:

- <https://www.bittensor.com/docs/migration>
- <https://www.bittensor.com/docs/guides/signed-requests>

Therefore no compatibility adapter for the archived v10 subnet template is
planned. The remaining protocol-hardening opportunities are application-level:
shared nonce storage if miner services ever run multiple workers, optional
drand/timelock composition for copy-resistant data-plane responses, explicit
caller policy beyond the current single-validator testnet configuration, and
operational monitoring. Those are separate from the already-correct decision
not to imitate removed v10 APIs.

Replayable artifacts:

| Artifact | Contents |
|---|---|
| `submission/evidence/bittensor-subnet-local-round1.json` | offline in-process protocol/scoring replay |
| `submission/evidence/bittensor-subnet-live-fanout-round1.json` | real HTTP fan-out before chain deployment |
| `submission/evidence/bittensor-subnet-testnet-round1.json` | signed public-endpoint round, scores, response hashes, UID mapping, weight extrinsic receipt |
| `submission/evidence/bittensor-subnet-testnet-deployment.json` | registration, axon publication, neuron and transaction evidence |
| `submission/evidence/bittensor-subnet-testnet-chain-readback.json` | chain neuron readback, empty pre-reveal weight matrix, timelocked commit metadata |
| `submission/evidence/bittensor-subnet-testnet-post-reveal-weights.json` | post-reveal validator weight row and quantization comparison |
| `submission/evidence/bittensor-subnet-incentive-v02-local.json` | replay of incentive v0.2 rules, duplicate penalty, latency fields, and fail-closed credit inputs |
| `submission/evidence/bittensor-subnet-incentive-v03-local.json` | replay of incentive v0.3 median-window rules on the synthetic fixture |
| `submission/evidence/bittensor-subnet-real-local-round1.json` | offline real-measurement fixture replay with per-window evidence |
| `submission/evidence/bittensor-subnet-testnet-fly-deployment.json` | stable Fly.io machine/IP proof, endpoint health, axon update extrinsics, and neuron readback |
| `submission/evidence/bittensor-subnet-testnet-fly-round1.json` | signed stable-endpoint incentive v0.2 round with measured latency, credits, UID mapping, and weight commit receipt |
| `submission/evidence/bittensor-subnet-testnet-real-round1.json` | signed stable-endpoint incentive v0.3 real-measurement round, UID mapping, and weight commit receipt |
| `submission/evidence/bittensor-subnet-testnet-real-post-reveal-weights.json` | post-reveal real-fixture validator weight row, quantization delta, and commit metadata |
| `submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json` | adversarial matrix showing v0.3 outcomes for copycat, zero-improvement, invalid, failure, and latency cases |
| `submission/evidence/bittensor-subnet-incentive-v05-swift-rerun.json` | Swift Bot Labs' independently supplied v0.5 many-hotkeys, bridge and exact-copy rerun tables, with verbatim outputs and publication scope |
| `submission/forward-rounds/` | four wave-1 forward rounds: metadata, frozen pretruth responses, pending OTS receipts, and distinct Bittensor channel-commitment anchors |
| `submission/forward-rounds-wave2/` | six mixed-species wave-2 rounds with three miners, real weather covariates, embedded chain-axon validation, frozen pretruth responses, and channel anchors |

### Remaining technical work before final submission

The checkpoint entry is complete enough to show the live subnet, but it is not
yet the strongest final submission. The remaining work is ordered by judging
impact rather than polish.

#### 1. Forward-looking real rounds — in progress, highest priority

The two-phase forward-round runner and first live pretruth round now exist, as
documented above. The remaining work is to complete the round rather than
design it from scratch:

1. wait for the 2026-12-26 holdout window and source publication;
2. score the already-frozen responses without admitting late data or responses;
3. aggregate the four rounds with equal round influence;
4. commit the aggregate forward-round weights on NetUID 778;
5. read back the post-reveal chain row;
6. append score/aggregate/reveal artifacts and update HackQuest.

This is the headline improvement over the historical fixture because the
channel-committed pretruth hashes are anchored before the scoring window opens.
The first wave still has only two miners and one scoring window, so it should
be presented as a mechanism proof, not as statistical evidence of broad
correction performance.

#### 2. Multi-window and multi-pair evaluation

The first wave covers four PM2.5 sensor/reference pairs; the second wave adds
PM10, a third miner and real weather covariates for the next holdout day.
`forward_aggregate.py` implements equal-round-influence aggregation. Remaining
work is temporal breadth: run later non-overlapping holdout waves, then
aggregate across waves as well as pairs. Keep frozen fixtures for deterministic
replay, but label live-forward evidence separately from historical-fixture
evidence.

#### 3. Adversarial incentive evidence — initial matrix complete

The first adversarial matrix is now implemented and published as
`submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json`.
Remaining work is depth rather than existence: add tune-overfit cases with
more realistic leakage patterns, multi-copycat collusion groups, validator
geography sensitivity, and eventually live signed-adversarial miners if that
adds evidence beyond the deterministic matrix.

#### 4. Repeatable validator operations

`forward_round.py` now packages the round lifecycle into explicit `open`,
`collect`, `anchor`, and `score` commands with immutable pretruth evidence and
idempotent channel-commitment verification; `forward_aggregate.py` packages
multi-round weight aggregation. Remaining work is operational: run these
phases remotely on a schedule, capture post-reveal chain rows automatically,
and keep heavy build/test execution off the space-constrained development Mac.

#### 5. Protocol-confidence pass — completed for v11 transport

The official v11 migration and signed-request documents were re-checked on
2026-12-25 and are cited above. They confirm that plain HTTP plus
`bt.http_auth`, operator-owned FastAPI/httpx stacks, `serve-axon` endpoint
metadata, and chain weight operations are the intended v11 shape. No archived
v10 Axon/Dendrite/Synapse compatibility adapter is needed. Remaining protocol
work is optional hardening: multi-worker nonce storage, richer caller policy,
monitoring, and possible drand/timelock data-plane copy resistance.

#### 6. Judge-facing evidence explorer and GTM refresh

Add one public page or document that lets a judge move from NetUID 778 to live
endpoint health, round artifacts, weight commits, post-reveal chain rows, and
the buyer-facing use case in a few clicks. Then refresh the final video and
HackQuest text after the stronger round evidence exists. The commercial wedge
should remain narrow: defensible low-cost PM sensor correction for
construction/demolition dust compliance first, EU air-quality operators second.

#### 6b. January 2027 cohort activation runbook

The 42-round daily-challenge cohort (Jan 5-11, 3 pairs x PM25/PM10) activates
in one batch operator session. Because the tune window is fixed across the
cohort and ends Jan 2 23:00 UTC — before any holdout begins — freezing all
rounds in a single session preserves commit-before-truth. Rounds are scored
with incentive v0.5 (overall-accuracy guard plus split, behaviour-aware
duplicate groups); frozen pilot waves remain v0.3.

Timing constraint: tune data is read from the sensor.community daily archive,
which lags publication by one to three days. The batch therefore cannot run
until the Jan 2 archive CSVs appear, and the first response deadline is
Jan 4 20:00 UTC. Monitor archive availability from the morning of Jan 3:

```
for id in 58553 83819 89661; do
  curl -s -o /dev/null -w "%{http_code} $id\n" \
    "https://archive.sensor.community/2027-01-02/2027-01-02_sds011_sensor_$id.csv"
done
```

Operator steps once all three return 200 (must finish before Jan 4 20:00 UTC):

```
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.cohort --preview   # no side effects
# build miners-cohort.json from registered intakes, then validate every entry
# against chain axons MINUTES before submitting — one stale axon stops round 1:
.venv-subnet/bin/python - <<'PYEOF'
from aeroloop_subnet.cohort import validate_cohort_roster
from aeroloop_subnet.forward_round import validate_miners_match_chain_axons
from aeroloop_subnet.validator_runner import load_miner_config
miners = load_miner_config("miners-cohort.json")
validate_cohort_roster(miners)
validate_miners_match_chain_axons(miners, netuid=778)
print("roster matches chain state and one-operator-one-seat policy")
PYEOF
.venv-subnet/bin/python -m aeroloop_subnet.cohort --submit \
    --miners-path miners-cohort.json                        # wallet-required
```

If the batch stops early (chain congestion, a transient archive failure, a
corrupt write), fix the cause and continue the same batch — never delete
evidence to start over:

```
.venv-subnet/bin/python -m aeroloop_subnet.cohort --submit \
    --miners-path miners-cohort.json --resume
```

`--resume` verifies completed rounds and skips them without any network or
chain work, picks half-finished rounds up at the step they reached (open,
collect or anchor), and refuses to touch anything inconsistent: corrupt
evidence, a roster file that differs from the pinned one, or a plan pin that
would change. Those stop the batch for manual inspection — the evidence
trail is append-only by design.

`--submit` opens, collects (btauth-signed) and anchors all rounds in deadline
order under `submission/cohort-jan2027/`, writing
`backend/aeroloop_subnet/cohort-waves.json` with pinned pretruth hashes.
Estimated chain cost: 42 anchors x ~0.014 testnet TAO in fees (~0.6 total);
verify the wallet balance first. If a deadline expires mid-batch, remaining
rounds are abandoned and the plan finalizes from completed rounds only — a
partial cohort is still valid evidence.

After activation:

1. Review the generated evidence and plan, then commit and push both.
2. Update the pinned `ref:` in `.github/workflows/cohort-waves.yml` to the
   activation commit and push again. Scoring ticks run every two hours from
   Jan 6-20 on GitHub-hosted runners, wallet-free, checkpointed per wave.
   Bootstrap the checkpoint chain with one manual dispatch
   (`gh workflow run cohort-waves.yml`) on Jan 6, 7 or 8; later scheduled
   ticks resume from the previous checkpoint automatically.
3. As each day's archive publishes, that wave scores automatically; the
   per-wave exports land in the `cohort-778-jan-2027` workflow artifact.
   Regenerate the subnet evidence page as artifacts land so the public
   calendar and standings stay current:
   `.venv-subnet/bin/python -m aeroloop_subnet.subnet_evidence_page`
4. Final cohort weights: after all waves reach AWAITING_APPROVAL, aggregate
   across every scored round directory with
   `python -m aeroloop_subnet.forward_aggregate --round-dir ... (all 42)`.
   Weight submission stays manual and operator-approved, exactly as in the
   pilot.

#### 7. Final freeze

Before final submission: rerun lint/tests, verify Fly.io health and chain
endpoints, confirm evidence hashes and artifact links, update HackQuest, and
record final `isSubmit` state only after explicit owner approval.
