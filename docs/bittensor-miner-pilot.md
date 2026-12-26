# Miner pilot outreach pack (DRAFT — adapt before posting)

Working notes for the operator running the first external miner recruitment
round on Bittensor testnet NetUID 778. Everything below is a draft: review and
adapt to the actual channel before sending, get explicit consent before any
signed preflight, and replace the `<ISSUE-LINK-TBD>` placeholder once the
intake issue actually exists.

The hook for invitations: **can your model beat the raw PM10 or PM2.5 sensor
on a day nobody has seen yet?**

## Facts to keep straight

- AeroLoop is a correction/validation subnet for environmental sensor series,
  live on Bittensor **testnet** NetUID 778.
- The public evidence is **ten commit-before-truth channel commitments** — a
  mechanism proof that responses existed before future data, not an accuracy
  benchmark.
- Three current miners (miner-a, miner-b, miner-c) are **owner-operated** with
  three distinct strategies; the point of the pilot is independent operators
  with their own strategies.
- The starter miner is a small, CPU-only reference implementation — no GPUs
  needed. Miners customise `fit()` and `MODEL`, nothing else.
- The signed preflight runs **before** an applicant spends anything on
  registration — no chain fees are required until compatibility is proven.
- Testnet costs are real once registration happens: registration burns test
  TAO, axon publication costs a fee. **No rewards, emissions, or mainnet
  incentives are promised.**
- New miners join **future waves only**; frozen rounds are immutable evidence.

Links to share:

- Miner quickstart: https://github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md
- Evidence page: https://aeroloop.fly.dev/static/subnet-evidence.html

## Draft: GitHub recruitment issue

> **Looking for independent miners — AeroLoop testnet subnet (NetUID 778)**
>
> AeroLoop scores corrections to real air-quality sensor series. Responses are
> committed on-chain before the future reference data exists; the current
> public proof is ten such commitments across two frozen waves.
>
> Can your model beat the raw PM10 or PM2.5 sensor on a day nobody has seen
> yet? We want 3–5 independent operators for the next wave. Run your own
> strategy — the starter miner is CPU-only and fits in one file
> (`backend/miner_starter.py`). What you need: a testnet wallet and a public
> numeric IPv4 endpoint serving signed `btauth/1` requests.
>
> Steps: follow the [miner quickstart](https://github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md),
> self-check offline, then open a miner-pilot issue here with your public
> `{id, uid, url, hotkey}` — never any private keys. Use `"pending"` for the UID
> so we can check compatibility before you spend test TAO on registration.
> Future waves only; no rewards promised.

Issue link (placeholder until created): `<ISSUE-LINK-TBD>`

## Draft: Discord post (< 280 chars)

> Can your model beat a raw PM10 sensor on an unseen day? AeroLoop is looking
> for 3–5 independent miners on Bittensor testnet 778. CPU starter, free
> compatibility check before registration. No rewards promised.
> https://github.com/udirobert/aeroloop

## Draft: X/Twitter thread (each post < 280 chars)

> 1/ We run a Bittensor testnet subnet (NetUID 778) scoring corrections to
> real air-quality sensor series. Miner responses are anchored on-chain before
> the future reference data exists — commit before truth.

> 2/ Can your model beat the raw PM10 or PM2.5 sensor on a day nobody has seen
> yet? Two frozen waves, ten channel commitments so far. Now opening the next
> wave to independent operators:
> github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md

> 3/ CPU-only starter miner, plug in your own `fit()`. Testnet only — no
> rewards promised, registration costs test TAO after a signed preflight.
> Future waves only; frozen evidence is never reopened.

## HackQuest checkpoint outline (draft, not the final submission)

- NetUID 778 testnet registration + validator UID 0 live.
- Two frozen commit-before-truth waves (4 + 6 rounds, channels anchored).
- Miner starter + quickstart published. Include the intake link only once live.
- Next checkpoint: first independent miner enrolled and preflighted; scored
  wave evidence after delayed-truth publication.

## Operator checklist

1. Target **3–5 independent operators**; enrol **at least two** independent
   miners in the first external wave (more is better — do not stop at two if
   more qualify).
2. Send **10–15 targeted invites** (known-good subnet builders, sensor/data
   folks), not a broadcast blast; link the quickstart and the intake issue
   once it exists (replace `<ISSUE-LINK-TBD>`).
3. Confirm independent operation, endpoint control and consent. Run the signed
   synthetic [preflight](bittensor-miner-quickstart.md#6-preflight-operator-run-synthetic-only)
   before the applicant spends any test TAO on registration.
4. After registration and axon publication, check the updated handoff against
   chain discovery. Add approved miners to future waves only.
