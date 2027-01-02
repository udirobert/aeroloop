# Miner quickstart — AeroLoop correction subnet (testnet NetUID 778)

This guide gets an independent miner answering AeroLoop correction challenges
from a fresh clone. It needs only the isolated subnet environment — no wallet,
database, dashboard, or other AeroLoop service is required to run or self-check
the miner. Everything here targets **Bittensor testnet only**; do not point any
of this at mainnet.

All commands run from the repository root unless a snippet shows `cd backend`.

## Try the six practice cases

You can try the competition starter against six historical cases on a clean
checkout with Python 3.14 and uv. No Bittensor SDK, wallet or test TAO:

```bash
cd backend
uv venv --python 3.14 .venv-trial
uv pip install --python .venv-trial/bin/python -r requirements-miner-trial.txt
.venv-trial/bin/python -m aeroloop_subnet.miner_trial
```

Add `--json` for per-case results. Edit only `fit()` and `MODEL` in
`backend/miner_starter.py`, leaving the `solve()` protocol checks intact.

This is **historical only**: six sensor/species combinations of Sensor.Community
hourly means against RIVM reference stations (modelled weather is a separate
dimension). The fit window is 19–22 December 2026 UTC and the practice test is
23–24 December UTC. Both are public tune data, not competition holdouts.
After the install step no network access is needed; no credentials, hardware
beyond a CPU, or registration are required, and there are no guarantees of
acceptance or reward.

Columns: **MAE gain** is raw minus corrected MAE in µg/m³. Positive means you
beat the raw sensor. **Quality credit** is the non-negative median of three
window improvements versus the v0.3 identity incumbent, before duplicates or
latency are considered; it is not an actual award. Do not tune your strategy
against the test slice. Use only the fit window for model selection.

The starter improved all 3 PM2.5 cases and worsened all 3 PM10 cases. Can your
model beat the raw PM10 sensor?

Interested but no endpoint yet? Comment on
[issue #1](https://github.com/udirobert/aeroloop/issues/1) with your preferred
pollutant and approach. No wallet details or IP needed for an enquiry. That is
an informal enquiry only. Official enrolment still goes through the intake
issue and signed preflight below. To actually host a miner, use the separate
subnet environment in step 1.

## 1. Isolated environment

```bash
cd backend
uv venv --python 3.14 .venv-subnet
uv pip install --python .venv-subnet/bin/python -r requirements-subnet.txt
cd ..
```

Keep this venv separate from the main backend `.venv`; the subnet dependencies
(`bittensor` SDK v11, `btcli`) are deliberately isolated. Because the venv is
never activated below, all snippets call `.venv-subnet/bin/python` and
`.venv-subnet/bin/btcli` directly from `backend/`.

## 2. Offline self-check

No keys, no server, no network — run from `backend/`:

```bash
cd backend
AEROLOOP_SUBNET_AUTH=0 .venv-subnet/bin/python -m miner_starter --check
```

This builds the deterministic **synthetic** fixture challenge, posts it to the
starter app over an in-process ASGI transport, and prints the response: model
name, parameters, and commitment hash. The `AEROLOOP_SUBNET_AUTH=0` prefix
matters if you previously exported auth settings — the check refuses to run
with auth enabled so it cannot accidentally hit the signed-request path. The
holdout rows never leave the fixture builder — the challenge a miner sees
contains only pre-cutoff tune rows. The printed `synthetic: true` flag is part
of the protocol: synthetic replay data is never a measurement.

## 3. Run a local miner

```bash
cd backend
.venv-subnet/bin/python -m miner_starter --port 8917
```

Binds `127.0.0.1:8917` and answers unsigned requests — fine for local
development and validator tests, **never for a public endpoint**.

Health check:

```bash
curl -s http://127.0.0.1:8917/health
# {"status":"ok","protocol_version":"aeroloop-correction/0.1","auth":false,"strategy":"starter-median-offset-v1"}
```

## 4. Customise the strategy

`backend/miner_starter.py` is intentionally small:

- `fit(challenge)` reads `challenge.tune` (only pre-cutoff rows with reference
  `actual` values) and returns a parameter dict. The starter picks the clamped
  median residual between the subject (or synthetic model) series and the
  reference.
- `MODEL` is the reported strategy name.
- `solve()` validates the protocol version, calls `fit`, runs the shared
  `validate_params` bounds check, then attaches a SHA-256 commitment to the
  canonical payload. That hash is **not** a signature — `btauth` authenticates
  the incoming validator request, not the miner response.

Replace `fit` and `MODEL` with your own strategy. Do **not** modify the
verifier, protocol schemas, or btauth boundary — the validator recomputes the
commitment hash and rejects anything that does not match the canonical
response payload.

### Scoring contract (what the validator enforces)

- Parameter keys must be exactly `scale`, `humidity_coef`, `wind_coef`,
  `precip_coef`, `bias` — all finite, within bounds:
  `scale [0.5, 3.0]`, `humidity_coef [-0.5, 0.5]`, `wind_coef [-1.0, 1.0]`,
  `precip_coef [-5.0, 5.0]`, `bias [-10.0, 10.0]`.
- The input series key depends on the challenge: `pm25_model`/`pm10_model`
  for synthetic challenges, `pm25_subject`/`pm10_subject` for measured
  (sensor.community) challenges. `challenge.species` is `"PM25"` or `"PM10"`;
  `challenge.synthetic` tells you which key family is present.
- Scoring is median per-window improvement in holdout MAE over the committed
  incumbent, capped by whole-period improvement: corrections that make the day
  worse overall earn zero. Exact, near-duplicate, or behaviourally duplicate
  corrections share one credit budget instead of winner-take-all; measured
  latency applies only a small multiplier. Cohort admission allows one
  weight-bearing seat per declared operator.

## 5. Going public — signed requests only

A public axon must verify `btauth/1` signed requests. The `--public` flag
refuses to bind `0.0.0.0` unless all of these are set:

```bash
export AEROLOOP_SUBNET_AUTH=1
export AEROLOOP_MINER_HOTKEY="<your miner hotkey SS58>"
export AEROLOOP_TRUSTED_VALIDATORS="5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT"
cd backend
.venv-subnet/bin/python -m miner_starter --public --port 8917
```

The validator address above is the AeroLoop validator hotkey on NetUID 778;
confirm it still resolves to **UID 0** with the `query neurons` command in
step 7 before trusting it.

Rules that keep you safe:

- **Never expose an unsigned server.** Without `AEROLOOP_SUBNET_AUTH` and both
  keys, `--public` exits before binding.
- **Never commit secrets.** Only public SS58 addresses go into config, command
  lines, and GitHub issues. Coldkey mnemonics and wallet files stay local.
- Run **one worker process** per miner; the solver is stateless.
- Serve a **numeric public IP** — the axon record stores an IPv4 integer, not
  a hostname.

## 6. Preflight (operator-run, synthetic only)

Before enrolment the validator operator runs a tune-only synthetic preflight —
no holdout data is sent and nothing is scored. It checks the `/health`
protocol, both PM2.5 and PM10 challenge handling, parameter bounds and
commitment hashes. It can run **before** you register or spend any test TAO,
so prove compatibility first.

Miners can exercise the same check locally with two terminals — no keys, no
auth variables on the client side. Terminal 1:

```bash
cd backend
AEROLOOP_SUBNET_AUTH=0 .venv-subnet/bin/python -m miner_starter --port 8917
```

Terminal 2, once `/health` answers:

```bash
cd backend
.venv-subnet/bin/python -m aeroloop_subnet.miner_preflight --url http://127.0.0.1:8917
```

Unsigned checks are localhost-only. For a public endpoint the operator runs
the signed variant (which also proves unsigned traffic is refused with
401/403), using their own validator wallet:

```bash
.venv-subnet/bin/python -m aeroloop_subnet.miner_preflight \
  --url "http://$PUBLIC_IP:8917" \
  --receiver "<miner hotkey SS58>" --wallet "$VALIDATOR_WALLET" \
  --validator-hotkey "$VALIDATOR_HOTKEY"
```

Passing preflight means **synthetic protocol compatibility only** — it is not
proof of endpoint ownership, not an accuracy result, and not wave eligibility.

## 7. Register and publish the axon (testnet, dry-run first)

Use a dedicated testnet wallet for this subnet. Registration burns test TAO
and serving the axon costs a transaction fee; the exact cost varies with the
current burn rate and chain conditions, so always inspect it with `--dry-run`
before approving anything. The values below are placeholders — set your own:

```bash
WALLET=your-wallet HOTKEY=your-hotkey MAX_BURN=1.0 PUBLIC_IP=203.0.113.10
```

- `WALLET`/`HOTKEY`: your coldkey name and hotkey name (not SS58 strings).
- `MAX_BURN`: the most test TAO you are willing to burn for registration; the
  dry run shows whether the current burn fits inside it.
- `PUBLIC_IP`: the numeric public IPv4 your miner process is listening on.

Register first and wait for it to finalise:

```bash
cd backend
.venv-subnet/bin/btcli --network test --wallet "$WALLET" --wallet-hotkey "$HOTKEY" \
  tx burned-register --netuid 778 --max-burn-tao "$MAX_BURN" --dry-run
```

If the dry run looks acceptable, rerun without `--dry-run` — that is the real
spend and needs your explicit approval. Then find your assigned UID (and
confirm the validator hotkey resolves to UID 0):

```bash
.venv-subnet/bin/btcli --network test --json query neurons --netuid 778
```

Only after your UID is assigned should you publish the axon. Verify the flag
exists on your installed version with
`.venv-subnet/bin/btcli tx serve-axon --help`, then dry-run it:

```bash
.venv-subnet/bin/btcli --network test --wallet "$WALLET" --wallet-hotkey "$HOTKEY" \
  tx serve-axon --netuid 778 --ip "$PUBLIC_IP" --port 8917 --dry-run
```

Again, rerun without `--dry-run` only after you have read the dry-run output
and accepted the fee. Recheck `query neurons` afterwards to confirm the axon
record.

## 8. Discovery (operator-run, read-only)

The operator builds the eligible-miner list from chain axon metadata plus an
explicitly approved handoff file:

```bash
# live, read-only chain query (operator only)
.venv-subnet/bin/python -m aeroloop_subnet.miner_discovery --approved approved.json --out miners.json

# or offline against a saved neurons dump
.venv-subnet/bin/python -m aeroloop_subnet.miner_discovery \
  --neurons neurons.json --approved approved.json --out miners.json
```

`approved.json` is a JSON array of operator-reviewed handoff objects like
the example in step 9, including the public `operator` label used for the
one-seat-per-operator cohort rule. Only neurons whose UID, hotkey and canonical
`http://<global IPv4>:<port>` axon match an approved row exactly become
`eligible`; everything else lands in `review` with a reason, and any drift,
duplicate or missing approved row fails the run without writing a partial
config. `--out` only ever creates a new file. Discovered addresses are never
probed — eligibility still requires the signed preflight above.

## 9. Hand your endpoint to the validator

Use the [miner pilot issue template](../.github/ISSUE_TEMPLATE/miner-pilot.md)
to request preflight before registration with `"uid": "pending"`. Update the
same issue once registered. Example public fields:

```json
{"id": "miner-d", "operator": "your-public-operator-handle", "uid": 4, "url": "http://203.0.113.10:8917", "hotkey": "<your hotkey SS58>"}
```

The validator operator whitelists trusted miner hotkeys and adds the endpoint
to the round miner config manually. New miners join **future waves only** —
frozen rounds are immutable evidence and are never reopened or recollected.
