# Kite × SERV builder rewards — entry prep

**Status: preparation only. Nothing submitted, nothing posted.** The owner
sends/merges. Program doc: [`kite-serv-builder-rewards.md`](kite-serv-builder-rewards.md).

## What the entry needs (from the program doc + open questions)

| Requirement | Have | Gap / action |
| --- | --- | --- |
| Public, working deployment | Fly.io app — see [`deployment.md`](deployment.md) | Verify after deploy |
| SERV used as an explicit, inspectable dependency | SERV proposers in the live tournament; provider evidence stored per proposal | Publish the provenance view (below) |
| SERV Graph / dependency declaration | — | **Confirm exact format with program contact** (doc flags this as unresolved) |
| Kite / x402 payment path | — | Paid verify endpoint design (below) |
| Open dev-data registration | — | Register the audit corpus under the KiteAI org (steps below) |
| Biweekly X posts | Drafts below | Owner posts from @trustfallxyz or as agreed |

Reward scale is small (5 USDC/month + streaks); the decision rule from the
program doc still applies: **do not let this displace deployment, Breathe
London access, or the open tournament.**

## 1. Provenance slice: make SERV inspectable

Every live proposal already persists `provider_evidence` (response id, finish
reason, tokens, cached tokens, schema keys) and a canonical `commit_payload`
with `proposer`, `model`, `uses_serv`, and the shared prompt hash. Expose it:

- `GET /tournament/live` — leaderboard of commitments (proposer, model,
  status, `improved_on_future`).
- `GET /tournament/live/{id}` — payload, recomputed hash, Merkle proof, anchor.

Action item: add a short section to `docs/architecture.md` showing a SERV
proposal's path prompt → payload → Merkle leaf → Base tx. This is the artifact
a judge can inspect without trusting the dashboard.

## 2. Paid verify endpoint (x402) — design only

Goal: a machine-payable endpoint that returns the verification appendix JSON
for one `(uid, species)`:

- `GET /verify/{uid}?species=PM10` priced at e.g. 0.05 USDC via x402 on Base.
- Settlement wallet: the existing dedicated anchor wallet (never the main
  wallet).
- Free tier stays: `/appendix/{uid}` remains public; the paid path exists to
  demonstrate an agent-payable audit service.
- Must not gate Breathe London data in a way that breaks OGL terms — check
  before enabling for BL-sourced sensors.

Implementation options to evaluate: `x402` FastAPI middleware vs a tiny
proxy. Confirm the current x402 flow with the Kite docs before building.

## 3. Open dev-data registration

Steps (confirm exact URLs with the program contact):

1. Create/confirm a KiteAI-org dataset entry for the audit corpus + anchors.
2. Point it at `connectors/README.md` (TimeF dataset rebuild) and
   `anchors/*.json` published records.
3. Licence: audit outputs CC-BY-4.0 with attribution to AeroLoop; upstream
   data keeps upstream licences (RIVM, sensor.community, Breathe London OGL).

## 4. X post drafts (owner posts; no links to unverified claims)

**Post A (deployment):**

> AeroLoop is now public: an independent auditor for air-quality data.
> Corrections are hashed and anchored on Base *before* the period they cover,
> scored on the future, rejected ideas kept. Dashboard + per-device
> verification appendices: https://aeroloop.fly.dev/

**Post B (SERV tournament):**

> Every SERV proposal in AeroLoop's correction tournament is committed as a
> SHA-256 hash inside a daily Merkle root (Base + OpenTimestamps) before its
> future truth exists. Same prompt for every proposer, Reppo soundness gate,
> rejected proposals stay in the record.

**Post C (appendix):**

> One page per device: daily averages vs the nearest qualifying reference
> monitor, R²/slope/NRMSE, drift heuristic — indicative against EPA-style
> targets, not a certification. Example: https://aeroloop.fly.dev/appendix/sc:89661?species=PM10&format=html

## Checklist before submission

- [x] Deployment verified end-to-end (dashboard, appendix, live tournament
      routes, admin gates, anchored demo batch on Base Sepolia — 2026-12-13)
- [ ] Program requirements confirmed in writing (SERV Graph, x402, dataset)
- [ ] Provenance doc section merged
- [ ] Owner approves texts; owner sends and posts
