---
name: Miner pilot intake
about: Offer an independent miner endpoint for a future AeroLoop testnet wave
title: "Miner pilot: <your miner name>"
labels: [miner-pilot]
---

<!--
Public information only. Never post passwords, seeds, coldkey names,
private keys, or anything other than the fields below.
-->

## Endpoint handoff

```json
{"id": "miner-d", "operator": "your-public-operator-handle", "uid": "pending", "url": "http://203.0.113.10:8917", "hotkey": "5..."}
```

- `id`: short public label for your miner (e.g. `miner-d`).
- `operator`: public operator handle used for the one-seat-per-operator
  cohort rule. Do not claim multiple independent operators for infrastructure
  you control.
- `uid`: your NetUID 778 UID if registration has finalised; `"pending"` is
  fine — the signed preflight runs before you spend anything on registration.
- `url`: canonical `http://<numeric IPv4>:<port>` only — no domains, no paths.
- `hotkey`: your miner's public hotkey SS58.

## Confirmations

- [ ] The IP and port above are mine and under my control.
- [ ] I operate this miner independently (my own strategy or a modified
      starter — not a copy of another participant's miner).
- [ ] I understand each declared operator receives at most one weight-bearing
      seat in a cohort roster; additional hotkeys may be shadow-tested but do
      not increase operator weight.
- [ ] My endpoint serves signed `btauth/1` requests only
      (`AEROLOOP_SUBNET_AUTH=1` with `AEROLOOP_MINER_HOTKEY` and
      `AEROLOOP_TRUSTED_VALIDATORS` configured).
- [ ] I consent to the validator running a signed preflight against my
      endpoint: an unauthenticated `GET /health`, one unsigned synthetic POST
      (expected to be refused), then signed tune-only synthetic challenges —
      no holdout data, no scoring.
- [ ] I understand this is **testnet only**, that registration burns test TAO
      and axon publication costs a fee, and that no rewards or mainnet
      incentives are promised.
- [ ] I understand acceptance applies to **future waves only** — frozen rounds
      are immutable and are never reopened.

## Notes (optional)

Anything else the operator should know: strategy summary, availability window,
contact handle. Keep it public-safe.
