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

- Final submission deadline: **2027-01-19 23:59 UTC+8 (15:59 UTC)**.
- Official schedule checked 2026-12-24: registration and submission are both
  open until the final deadline. Checkpoint #1 has passed; Checkpoint #2
  (Working Prototype) ends **2026-12-25 23:59 UTC+8 (15:59 UTC)**. The public
  page presents checkpoints as schedule milestones but does not state that
  missing one eliminates eligibility; still confirm in HackQuest because they
  may affect feedback or visibility.
- Reward announcement is scheduled for **2027-01-23 23:59 UTC+8 (15:59 UTC)**.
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
  limits, and validator-only challenge access.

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

Known v0.3 limitations to address before mainnet-style claims: latency depends
on validator geography as well as miner cost; the median-window rule is robust
but still not a long-horizon EMA or reputation system; and the mechanism does
not yet model explicitly metered inference cost. These limitations should stay
in the submission rather than being smoothed over.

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

### Phase 3 — testnet deployment

- [x] Create the subnet on Bittensor testnet.
- [x] Record the NetUID and exact transaction evidence.
- [x] Register at least two miner identities and one validator identity.
- [x] Run one validator scoring round against fixture challenges.
- [x] Publish weights and provide a reproducible verification path.
- [x] Keep the service small: one species, a fixed synthetic challenge corpus,
      one clearly-labelled frozen real measurement fixture, and explicit
      limitations.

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

## Testnet deployment status — 2026-12-25

**AeroLoop is live on Bittensor testnet as NetUID `778`.**

Public chain identities:

| Role | UID | Hotkey |
|---|---:|---|
| subnet owner / validator | 0 | `5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT` |
| miner-a / heuristic | 1 | `5DtepbkKQHJYeYaLC4T9CRZdFcZn8EP85oT4HshGzR2xgy1G` |
| miner-b / conservative | 2 | `5CJKxZcBG1zjxbPx43bJEBEsHDvumCA89fqm3y9Ls5QvfhkJ` |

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
| stable-infrastructure weight commit | `8738913-0006` | incentive v0.2 round through the Fly.io endpoints; timelocked commit accepted |
| real-fixture weight commit | `8739043-0007` | incentive v0.3 round on the frozen sensor.community/RIVM fixture; post-reveal row confirmed after 2026-12-25 16:00:39 UTC |

The first proof used authenticated ngrok TCP tunnels to local FastAPI miners.
Those endpoints were intentionally ephemeral and have now been replaced.

Current stable miner endpoints:

- miner-a: `http://137.66.7.96:8918` — `/health` reports `auth: true`, strategy `heuristic`
- miner-b: `http://137.66.7.96:8919` — `/health` reports `auth: true`, strategy `conservative`

### Stable miner infrastructure

The Fly.io replacement is deployed as `aeroloop-subnet-miners` in `iad`:

- `backend/Dockerfile.subnet-miners` builds a small two-miner image;
- `backend/subnet_miners_entrypoint.sh` runs miner-a on port `8918` and miner-b
  on port `8919`, each with its own public hotkey and the validator hotkey as
  the only trusted signed caller;
- `fly.subnet.toml` exposes both as raw TCP services and keeps one shared-cpu
  512MB machine running. `flyctl config validate -c fly.subnet.toml` passes;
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

### Remaining technical work before final submission

The checkpoint entry is complete enough to show the live subnet, but it is not
yet the strongest final submission. The remaining work is ordered by judging
impact rather than polish.

#### 1. Forward-looking real rounds — highest priority

The frozen sensor.community/RIVM fixture is real measurement data, but because
it is public historical data it cannot be a production-secure hidden holdout.
The final mechanism should therefore operate as a time-bounded forward round:

1. validator selects a sensor/reference pair and issues a challenge before the
   post-cutoff reference window is available;
2. miners receive only pre-cutoff tune rows and return signed responses before
   the response deadline;
3. the validator stores response payloads, response hashes, receive times, and
   chain/anchor evidence before truth collection;
4. after reference publication, the validator downloads the post-cutoff truth,
   scores the already-received responses, commits weights, observes the reveal,
   and appends a replayable evidence bundle.

This converts the current "real but historical" proof into the intended
commit-before-truth mechanism. The first implementation can use a modest
hourly horizon; it does not need a long tournament to be meaningful.

#### 2. Multi-window and multi-pair evaluation

Run more than one forward round and, where data availability permits, more
than one sensor/reference pair or pollutant. Aggregate results across windows
so a single lucky site or week cannot dominate the evidence. Keep frozen
fixtures for deterministic replay, but label live-forward evidence separately
from historical-fixture evidence.

#### 3. Adversarial incentive evidence

Add explicit test/live miner cases for exact copycat, near-copycat,
zero-improvement incumbent repetition, tune-overfit/poor-holdout behavior,
slow response, malformed response, and transport failure. Publish a compact
matrix showing the weight or rejection each case receives. The current v0.3
rules are implemented; what judges still need is legible evidence of those
rules firing.

#### 4. Repeatable validator operations

Package the validator round runner so it can be executed remotely on a
schedule without manual local orchestration: collect responses, persist
pre-truth evidence, collect reference truth later, score, commit weights, and
capture post-reveal chain rows. Keep heavy build/test execution off the
space-constrained development Mac.

#### 5. Protocol-confidence pass

The current implementation follows the documented Bittensor v11 plain HTTP +
`bt.http_auth` model rather than the removed v10 Axon/Dendrite/Synapse stack.
Before final submission, re-check current v11 documentation/examples and cite
them precisely. Only build a further adapter if the current interface is shown
to diverge from what v11 subnet operators are expected to run; do not migrate
merely to imitate an archived template.

#### 6. Judge-facing evidence explorer and GTM refresh

Add one public page or document that lets a judge move from NetUID 778 to live
endpoint health, round artifacts, weight commits, post-reveal chain rows, and
the buyer-facing use case in a few clicks. Then refresh the final video and
HackQuest text after the stronger round evidence exists. The commercial wedge
should remain narrow: defensible low-cost PM sensor correction for
construction/demolition dust compliance first, EU air-quality operators second.

#### 7. Final freeze

Before final submission: rerun lint/tests, verify Fly.io health and chain
endpoints, confirm evidence hashes and artifact links, update HackQuest, and
record final `isSubmit` state only after explicit owner approval.
