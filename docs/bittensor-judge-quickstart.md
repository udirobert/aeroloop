# AeroLoop Bittensor judge quickstart

Status: **2026-12-25, forward scoring pending**. AeroLoop is live on Bittensor
testnet as subnet **NetUID 778**. This page is the shortest path to verifying
what is real, what is proven, and what remains in progress.

## The claim being tested

AeroLoop is a correction/verification subnet for environmental sensor data.
Miners compete to correct low-cost air-quality sensor series using only
pre-cutoff tuning data. The validator freezes their responses before future
reference truth is available, anchors the frozen response bundle on chain, then
scores corrections against later published reference measurements.

The current testnet wave uses real sensor.community and RIVM measurements. It
is a mechanism proof with two deterministic miners and four sensor/reference
pairs, not a statistically broad accuracy benchmark. A third robust miner is
now registered for later waves, but it is intentionally absent from this wave
because the two-miner responses were frozen first.

## Live chain identities

| Role | UID | Hotkey |
|---|---:|---|
| subnet owner / validator | 0 | `5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT` |
| miner-a, heuristic OLS | 1 | `5DtepbkKQHJYeYaLC4T9CRZdFcZn8EP85oT4HshGzR2xgy1G` |
| miner-b, conservative interpolation | 2 | `5CJKxZcBG1zjxbPx43bJEBEsHDvumCA89fqm3y9Ls5QvfhkJ` |
| miner-c, robust Huber (future waves) | 3 | `5H9d6mpfbRdtHcjLpdG7T3rcPEbd4ZX9mxrHco51KMm6rHXL` |

Registered chain endpoints are plain-HTTP testnet services:

```bash
curl http://137.66.7.96:8918/health
curl http://137.66.7.96:8919/health
curl http://137.66.7.96:8920/health
```

At the last check all three returned `200` with authentication enabled and
distinct `heuristic` / `conservative` / `robust` strategies.

Chain readback:

```bash
btcli --network test --json query neurons --netuid 778
```

`submission/forward-rounds/chain-axon-validation-2026-12-25.json` records the
comparison for the two miners in the frozen wave.
`submission/evidence/bittensor-subnet-testnet-miner-c-deployment.json` records
miner-c registration `8741928-0007`, axon publication `8741952-0006`, health
and chain-axon validation.

## Forward commit-before-truth wave

All times are UTC. Every response bundle was frozen and anchored before the
2026-12-25 20:00 response deadline and before the 2026-12-26 00:00 holdout
start.

| Directory | Pair | pretruth SHA-256 | channel | commitment extrinsic |
|---|---|---|---:|---|
| `submission/forward-rounds/round1` | `sc:89661` / `NL49680` | `3166c238c8191a782a79da5e16b63f3f1386ff8975c6d32292d78dc5701b769e` | 0 | `8739570-0006` |
| `submission/forward-rounds/round2f-sc83819` | `sc:83819` / `NL50011` | `f7ad9ca4a877b6ebb0fb64d0aa9b08480f70aec95daf6f317aff344f1b23321d` | 4 | `8739712-0006` |
| `submission/forward-rounds/round3f-sc58553` | `sc:58553` / `NL10937` | `a39377a27df1193f9b011067976cbbde72db577c478736dfa48147cb2d3be62e` | 5 | `8739708-0007` |
| `submission/forward-rounds/round4f-sc93588` | `sc:93588` / `NL01493` | `3651a445aaddea37d4a1eb50df9de81e50c28ffe4580d96fc2653ab10f969d86` | 6 | `8739710-0006` |

For example, round1 can be queried directly:

```bash
shasum -a 256 submission/forward-rounds/round1/pretruth.json
btcli --network test --json query channel-commitment \
  --netuid 778 --mechid 0 --channel 0 \
  --hotkey 5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT
```

The commitment data is the raw SHA-256 bytes of `pretruth.json`, hex encoded.
Each round directory also contains `chain-anchor.json` with the submission
extrinsic, readback, inclusion block timestamp, and boolean timing proof.

A local consistency check across the whole wave:

```bash
python3 - <<'PY'
import hashlib, json
from pathlib import Path

for path in sorted(p for p in Path('submission/forward-rounds').iterdir() if p.is_dir()):
    pretruth = path / 'pretruth.json'
    anchor = json.loads((path / 'chain-anchor.json').read_text())
    digest = hashlib.sha256(pretruth.read_bytes()).hexdigest()
    timing = anchor['timing_proof']
    print(path.name, digest == anchor['pretruth_sha256'],
          timing['before_response_deadline'], timing['before_holdout_start'])
PY
```

Every row should print three `True` values.

## What is already proven

- The subnet exists on Bittensor testnet as NetUID 778.
- Miner UIDs 1 and 2 are registered and their axons point to the Fly-hosted
  services used for collection.
- Requests are hotkey-signed with the v11 `bt.http_auth` scheme.
- Miner responses for the forward wave were collected through the registered
  endpoints, frozen in immutable pretruth files, and anchored on chain before
  the response deadline and holdout window.
- The aggregation path refuses rounds without valid before-truth anchors and
  produces one aggregate weight vector rather than letting later rounds erase
  earlier rounds.
- The adversarial replay matrix shows exact/near copycats, incumbent repeats,
  poor holdout responses, malformed commitments, transport failures, and slow
  responses receiving the intended zero or reduced weight.

## What is not yet claimed

- The forward wave is **not yet scored**. Scoring deliberately waits until the
  2026-12-26 archives are published. `aggregate-2026-12-26.json` and
  `aggregate-2026-12-26-post-reveal.json` will be the artifacts to inspect
  after that step.
- Two deterministic miners are enough to test the mechanism, not enough to
  represent a competitive mining market.
- Four PM2.5 pairs in the Netherlands are enough to prove multi-pair evidence,
  not enough to demonstrate broad species/geography coverage.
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

- `/static/subnet-evidence.html` on the live dashboard — generated visual
  evidence page (static snapshot; check its generation time)
- `docs/bittensor-hackathon.md` — full technical evidence and operational notes
- `submission/forward-rounds/` — frozen forward-round artifacts
- `submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json` —
  adversarial incentive replay matrix
- `docs/architecture.md` — broader AeroLoop architecture
