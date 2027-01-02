# AeroLoop Bittensor judge quickstart

Status: **2027-01-02, pilot waves scored; January cohort activation pending
archive availability**. AeroLoop is live on Bittensor testnet as subnet
**NetUID 778**. This page is the shortest path to verifying what is real, what
is proven, and what remains in progress.

## The claim being tested

AeroLoop is a correction/verification subnet for environmental sensor data.
Miners compete to correct low-cost air-quality sensor series using only
pre-cutoff tuning data. The validator freezes their responses before future
reference truth is available, anchors the frozen response bundle on chain, then
scores corrections against later published reference measurements.

There are now two frozen forward waves:

- **wave 1:** four PM2.5 sensor/reference pairs, two deterministic miners,
  neutral weather placeholders, holdout day 2026-12-26;
- **wave 2:** three PM2.5 and three PM10 pairs, all three miners, real
  Open-Meteo weather covariates, holdout day 2026-12-27.

Both waves use real sensor.community subject measurements and RIVM reference
measurements for the tune rows. They are mechanism proofs, not statistically
broad accuracy benchmarks.

## Live chain identities

| Role | UID | Hotkey |
|---|---:|---|
| subnet owner / validator | 0 | `5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT` |
| miner-a, heuristic OLS | 1 | `5DtepbkKQHJYeYaLC4T9CRZdFcZn8EP85oT4HshGzR2xgy1G` |
| miner-b, seeded conservative variant | 2 | `5CJKxZcBG1zjxbPx43bJEBEsHDvumCA89fqm3y9Ls5QvfhkJ` |
| miner-c, adaptive weather-aware robust | 3 | `5H9d6mpfbRdtHcjLpdG7T3rcPEbd4ZX9mxrHco51KMm6rHXL` |
| temp3st, independent robust affine | 4 | `5DCy69Zo6FCrE5UdnFchBzNFozYJthd4gLTk5T8U9pmrRqYL` |
| aulia, independent validated LAD weather | 5 | `5GTq491Bm4rAzZDsshfdebM1jmvzj4CrdD9gvtWAz7MmHjFa` |

Registered chain endpoints are plain-HTTP testnet services:

```bash
curl http://137.66.7.96:8918/health
curl http://137.66.7.96:8919/health
curl http://137.66.7.96:8920/health
curl http://66.33.22.224:17635/health
curl http://191.222.39.225:8917/health
```

At the last check all five returned `200` with authentication enabled. The
team endpoints report distinct `heuristic` / `seeded-conservative` / `robust`
strategies; temp3st reports `temp3st-robust-affine-v1` and aulia reports
`validated-lad-weather-v1`. miner-b's seeded variant is deterministic but its
seed is not public; frozen wave-1/2 responses remain the historical public
`conservative` implementation. For the January cohort only miner-b occupies
the team's single weight-bearing seat. Miner-c's robust
strategy uses deterministic adaptive weather-aware Huber fitting in the deployed
image; wave-2 response bundles show the resulting model string
`deterministic-adaptive-robust-weather-v1`.

Chain readback:

```bash
btcli --network test --json query neurons --netuid 778
```

`submission/forward-rounds/chain-axon-validation-2026-12-25.json` records the
comparison for the two miners in wave 1. Wave-2 pretruth bundles embed fresh
chain-axon validation rows for all three miners.
`submission/evidence/bittensor-subnet-testnet-miner-c-deployment.json` records
miner-c registration `8741928-0007`, axon publication `8741952-0006`, health
and chain-axon validation.
`submission/evidence/bittensor-subnet-testnet-adaptive-miner-c-deployment.json`
records the later adaptive image and its frozen wave-2 response evidence.

## Wave 1 — four PM2.5 rounds, two miners

All times are UTC. Every response bundle was frozen and anchored before the
2026-12-25 20:00 response deadline and before the 2026-12-26 00:00 holdout
start.

| Directory | Species | Pair | pretruth SHA-256 | Channel | Commitment |
|---|---|---|---|---:|---|
| `submission/forward-rounds/round1` | PM25 | `sc:89661` / `NL49680` | `3166c238c8191a782a79da5e16b63f3f1386ff8975c6d32292d78dc5701b769e` | 0 | `8739570-0006` |
| `submission/forward-rounds/round2f-sc83819` | PM25 | `sc:83819` / `NL50011` | `f7ad9ca4a877b6ebb0fb64d0aa9b08480f70aec95daf6f317aff344f1b23321d` | 4 | `8739712-0006` |
| `submission/forward-rounds/round3f-sc58553` | PM25 | `sc:58553` / `NL10937` | `a39377a27df1193f9b011067976cbbde72db577c478736dfa48147cb2d3be62e` | 5 | `8739708-0007` |
| `submission/forward-rounds/round4f-sc93588` | PM25 | `sc:93588` / `NL01493` | `3651a445aaddea37d4a1eb50df9de81e50c28ffe4580d96fc2653ab10f969d86` | 6 | `8739710-0006` |

Miner-c is deliberately absent from wave 1 because those two-miner responses
were frozen before miner-c existed. Do not treat that as a hidden miner or a
rewritten round.

## Wave 2 — mixed PM2.5/PM10, three miners, real weather

All times are UTC. Wave-2 responses were collected between 01:34:45 and
01:35:53 on 2026-12-26, before the 2026-12-26 20:00 response deadline and
before the 2026-12-27 00:00 holdout start. Each pretruth hash was then anchored
on chain before both cutoff points.

| Directory | Species | Pair | pretruth SHA-256 | Channel | Commitment |
|---|---|---|---|---:|---|
| `submission/forward-rounds-wave2/pm10-sc58553` | PM10 | `sc:58553` / `NL10937` | `a004e733fdc17e10135828cbf10c388f1a201aa44c2e7fd5b39cbfc5211af9f8` | 10 | `8742063-0008` |
| `submission/forward-rounds-wave2/pm10-sc83819` | PM10 | `sc:83819` / `NL50011` | `9ac1dc6fc28adace7205accef07b7126ae475fdb46570c8a814ff77a425113f4` | 11 | `8742065-0007` |
| `submission/forward-rounds-wave2/pm10-sc89661` | PM10 | `sc:89661` / `NL49680` | `d8b98f8fc619a66bcb6010bc49afedfe3a96d7fd6436ace327c0e59182706741` | 12 | `8742067-0006` |
| `submission/forward-rounds-wave2/pm25-sc58553` | PM25 | `sc:58553` / `NL10937` | `8ee63f11783e32cc9c8f4e5c7ff717b6a05342f5a3e95e77824c665634b63cec` | 13 | `8742073-0007` (recovered) |
| `submission/forward-rounds-wave2/pm25-sc83819` | PM25 | `sc:83819` / `NL50011` | `5007ea09ed2bf33c66cf3a14de228c4db85e0d8b0abe1adefa1f1977f166319f` | 14 | `8742081-0007` |
| `submission/forward-rounds-wave2/pm25-sc89661` | PM25 | `sc:89661` / `NL49680` | `2ad6371a14e5bfad49e4d1534e4e358b531479b2617bf77444b79cc948ca6d16` | 15 | `8742083-0006` |

For `pm25-sc58553`, the first commitment transaction succeeded, but the
immediate post-submit block-info read hit a transient endpoint timeout, so the
original extrinsic id was never recorded locally. The subsequent channel
readback is preserved unchanged in `chain-anchor.json`, including inclusion
block `8742073`, timestamp `2026-12-26T01:38:24+00:00`, and exact hash match.
The extrinsic id was recovered **independently** afterwards: the block's
extrinsics were scanned for the `Commitments.set_commitment_to` call whose
decoded target matches the recorded netuid, mechanism, channel, hotkey and
`Raw32` hash field, and its `Commitments.Commitment` +
`System.ExtrinsicSuccess` events confirm it succeeded at index 7 — that is
extrinsic `8742073-0007`. The recovery receipt lives in the separate
`chain-recovery.json` artifact; the original evidence files are preserved
byte-for-byte (`round.json` still records `extrinsic_id: null`).

Wave 2 uses hourly Open-Meteo archive covariates at the RIVM reference-station
coordinates. These weather fields are exogenous inputs, not measurements of the
pollution target. Miners commit correction parameters rather than future
predictions, so they never receive future weather or future reference truth.

## Verifying a commitment

For example, wave-1 round1 can be queried directly:

```bash
shasum -a 256 submission/forward-rounds/round1/pretruth.json
btcli --network test --json query channel-commitment \
  --netuid 778 --mechid 0 --channel 0 \
  --hotkey 5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT
```

The commitment data is the raw SHA-256 bytes of `pretruth.json`, hex encoded.
Each round directory also contains `chain-anchor.json` with the submission or
readback evidence, inclusion block timestamp, and boolean timing proof.

The packaged verifier checks every round offline — file hashes, artifact
kinds, timing proofs, exact extrinsic index inside the recorded block, and the
recovery receipt where present:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.forward_proof \
  ../submission/forward-rounds/*/round.json \
  ../submission/forward-rounds-wave2/*/round.json
```

Each line prints the round id, its resolved extrinsic id, and whether the
receipt was `submitted` or `recovered`. A read-only chain recheck — no keys,
no wallet, no writes — replays the same evidence against live testnet block
data:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.forward_proof \
  --check-chain ../submission/forward-rounds-wave2/pm25-sc58553/round.json
```

A local consistency check across both waves:

```bash
python3 - <<'PY'
import hashlib, json
from pathlib import Path

for base in (Path('submission/forward-rounds'), Path('submission/forward-rounds-wave2')):
    for path in sorted(p for p in base.iterdir() if p.is_dir()):
        pretruth = path / 'pretruth.json'
        anchor = json.loads((path / 'chain-anchor.json').read_text())
        digest = hashlib.sha256(pretruth.read_bytes()).hexdigest()
        timing = anchor['timing_proof']
        print(path.parent.name + '/' + path.name,
              digest == anchor['pretruth_sha256'],
              timing['before_response_deadline'],
              timing['before_holdout_start'])
PY
```

Every row should print three `True` values.

Cold dry-run, 2027-01-02 (timed, from this document alone): all five miner
health endpoints returned 200 in <0.5 s each; the offline verifier passed
10/10 rounds in ~1 s; the consistency snippet printed 30/30 `True`; the
read-only `--check-chain` recheck of the recovered wave-2 round passed
against live testnet in ~3 s (no `btcli`, wallet, or keys needed — the
`btcli` commands above are optional corroboration); a local synthetic round
replayed in ~0.5 s. Total judge path: minutes, not hours.

## What is already proven

- The subnet exists on Bittensor testnet as NetUID 778.
- Miner UIDs 1, 2 and 3 are registered and their axons point to the Fly-hosted
  services used for collection.
- Requests are hotkey-signed with the v11 `bt.http_auth` / `btauth/1` scheme.
  This is the intended Bittensor v11 transport model; the removed v10
  Axon/Dendrite/Synapse APIs are not a compatibility target.
- Miner responses for both forward waves were collected through the registered
  endpoints, frozen in immutable pretruth files, and anchored on chain before
  their response deadlines and holdout windows.
- The aggregation path refuses rounds without valid before-truth anchors and
  produces one aggregate weight vector rather than letting later rounds erase
  earlier rounds. Both waves have been scored from the frozen bundles
  (see "What is not yet claimed" for the wave-2 on-chain submission).
- The adversarial replay matrix shows exact/near copycats, incumbent repeats,
  poor holdout responses, malformed commitments, transport failures, and slow
  responses receiving the intended zero or reduced weight.

## What is not yet claimed

- Both forward waves **are scored** (updated after a cold dry-run found this
  section stale): wave 1 was scored on 2026-12-27
  (`submission/forward-rounds/aggregate-2026-12-26.json`, weights
  miner-a 0.3332 / miner-b 0.6668; that aggregate records no chain weight
  submission). Wave 2 was scored on 2026-12-28
  (`submission/forward-rounds-wave2/aggregate-2026-12-27.json`): weights
  were submitted on chain in extrinsic `8767765-0006` (UID 1: 0.2909,
  UID 2: 0.3902, UID 3: 0.3189), with the post-reveal readback in
  `aggregate-2026-12-27-post-reveal.json`.
- Three deterministic miners are enough to test distinct strategies and the
  mechanism, not enough to represent a competitive mining market.
- Ten rounds across two days are stronger than the original single fixture,
  but still not broad temporal/geographic evidence.
- OpenTimestamps receipts are secondary and still pending calendar confirmation;
  the Bittensor channel commitments are the primary machine-checkable timestamp
  evidence.
- Plain HTTP is consistent with the current Bittensor v11 guide but does not
  provide TLS. This is acceptable for the testnet proof and should be hardened
  before mainnet-like operation.

## Replays and tests

If the subnet environment is not already installed:

```bash
cd backend
uv venv --python 3.14 .venv-subnet
uv pip install --python .venv-subnet/bin/python \
  -r requirements-subnet.txt -r requirements-dev.txt
```

Then run the focused suite:

```bash
cd backend
.venv-subnet/bin/python -m pytest -q \
  tests/test_subnet.py \
  tests/test_forward_round.py \
  tests/test_forward_aggregate.py \
  tests/test_forward_wave.py \
  tests/test_adversarial_matrix.py
```

A deterministic synthetic round can be replayed without network access:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.local_round \
  --out /tmp/aeroloop-subnet-evidence.json
```

The adversarial matrix can be regenerated with:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.adversarial_matrix \
  --out ../submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json
```

## Buyer-facing interpretation

The first buyer wedge is not “Bittensor infrastructure”; it is independently
verifiable correction of low-cost PM sensors for construction/demolition dust
monitoring and EU air-quality compliance workflows. The subnet is the mechanism
that keeps correction suppliers honest: competitors respond before truth is
available, cannot alter those responses afterward without detection, and are
scored against independent reference monitors. A buyer-facing output is an audit
appendix with the sensor/reference pair, correction evidence, rejected
approaches, and chain timing proofs.

## Where to go next

- `/subnet-evidence` on the live dashboard — generated visual
  evidence page (static snapshot; check its generation time)
- `docs/bittensor-hackathon.md` — full technical evidence and operational notes
- `submission/forward-rounds/` — frozen wave-1 artifacts
- `submission/forward-rounds-wave2/` — frozen wave-2 artifacts and manifest
- `submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json` —
  adversarial incentive replay matrix
- `docs/architecture.md` — broader AeroLoop architecture
