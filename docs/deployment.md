# Deployment runbook (Fly.io)

Public instance: **https://aeroloop.fly.dev/**

## Shape

- One Fly machine (`shared-cpu-1x`, 512 MB) in `lhr`; SQLite + anchors live on
  the `aeroloop_data` volume mounted at `/data`.
- `DATABASE_PATH=/data/aeroloop.db`, `ANCHORS_DIR=/data/anchors`.
- On first boot the entrypoint copies `seed/aeroloop.db` (a snapshot of the NL
  audit corpus: 1,426 sensors, 350 reference sites, 33 audits) onto the volume.
  Later boots never overwrite.
- `auto_stop_machines = "stop"` — expect a cold start (~2–5 s) on first request.

## Files

- [`fly.toml`](../fly.toml), [`backend/Dockerfile`](../backend/Dockerfile),
  [`backend/entrypoint.sh`](../backend/entrypoint.sh),
  [`.dockerignore`](../.dockerignore), seed DB in `seed/aeroloop.db`.

## Secrets (names only)

`OPEN_METEO_AQ_URL`, `OPEN_METEO_WEATHER_URL`, `LLM_BASE_URL`, `LLM_MODEL`,
`LLM_API_KEY`, `LLM_FALLBACK_BASE_URL`, `LLM_FALLBACK_MODEL`,
`LLM_FALLBACK_API_KEY`, `LONDON_LAT`, `LONDON_LON`, `TABPFN_ACCESS_TOKEN`,
`SERV_API_KEY`, `BASE_ANCHOR_PRIVATE_KEY`, `BASE_CHAIN_ID`, `BASE_RPC_URL`,
`REPPO_API_KEY`, `CARTO_API_KEY`, `ADMIN_TOKEN`.

`ADMIN_TOKEN` was generated locally and stored in `backend/.env.local`
(gitignored, mode 600). Mutating endpoints require the header
`X-Admin-Token: <token>`.

Re-import after edits (values are piped via stdin, never printed):

```bash
cd /Users/udingethe/Dev/products/aeroloop
{ grep -E '^(SERV_API_KEY|REPPO_API_KEY|...|BASE_RPC_URL)=' backend/.env; \
  cat backend/.env.local; } | fly secrets import
```

## Deploy / operate

```bash
fly deploy --remote-only --ha=false          # build + release (remote builder)
fly logs                                      # runtime logs
fly ssh console                               # shell on the machine
fly apps restart aeroloop                     # restart
```

Anchoring on prod (admin header, day must be finished UTC):

```bash
curl -X POST "https://aeroloop.fly.dev/anchors/build?date=YYYY-MM-DD" \
  -H "X-Admin-Token: $ADMIN_TOKEN"
curl -X POST "https://aeroloop.fly.dev/anchors/upgrade-ots" \
  -H "X-Admin-Token: $ADMIN_TOKEN"
```

Live tournament on prod (≥6 matched pairs required):

```bash
curl -X POST "https://aeroloop.fly.dev/tournament/live/commit" \
  -H "X-Admin-Token: $ADMIN_TOKEN"
curl "https://aeroloop.fly.dev/tournament/live"
curl -X POST "https://aeroloop.fly.dev/tournament/live/<id>/resolve" \
  -H "X-Admin-Token: $ADMIN_TOKEN"
```

Public checks (no token): `/`, `/overview`, `/appendix/sc:89661?species=PM10&format=html`,
`/sensor-trust`, `/commitments/recent`, `/anchors`.

## Backup the volume

```bash
fly ssh sftp get /data/aeroloop.db ./data/aeroloop-fly.db
fly ssh sftp get /data/anchors/YYYY-MM-DD.json ./anchors/
```

## Mainnet anchoring (active)

Production anchors on **Base mainnet** (`BASE_CHAIN_ID=8453`,
`BASE_RPC_URL=https://mainnet.base.org`), and so does local `.env`. Wallet
**0x408d73A4794eDe887eE009000A71fBb7C7ba57B0** holds a small Base-mainnet
balance for gas.

A root that was published earlier on Sepolia can be anchored on mainnet
without rebuilding the batch:

```bash
curl -X POST "https://aeroloop.fly.dev/anchors/<anchor_id>/chains/anchor?chain_id=8453" \
  -H "X-Admin-Token: $ADMIN_TOKEN"
```

Each chain's tx is stored separately (`anchor_chains`), `/anchors` and the
commitment views expose a `chains` list, and `existed_by` is the **earliest
confirmed** chain block time. To go back to testnet for a demo, pass
`chain_id=84532` or flip the secrets.

Local anchoring matches prod only while `backend/.env` has the same
`BASE_CHAIN_ID` / `BASE_RPC_URL`.

## Known limits

- Single machine, SQLite — no horizontal scale-out; fine for this workload.
- `BASE_ANCHOR_PRIVATE_KEY` is a dedicated low-balance wallet; it is used for
  both anchors and (if enabled) x402 settlement. Never reuse a main wallet.
- Cold starts reset in-process caches only; DB and anchors persist on the
  volume.
- Admin-gated on the public instance (401 without `X-Admin-Token`):
  `/tournament`, `/self-improve`, `/demo-day`, `/tournament/live/commit`,
  `/tournament/live/{id}/resolve`, `/anchors/build`, `/anchors/upgrade-ots`.
  Read endpoints stay public.
