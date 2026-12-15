# Kite × SERV Builder Rewards — evaluation

> **Status: active program, not entered.** Evaluation note added 2026-12-13.
> Source: https://gokite.community/online/kite-serv-builder-rewards-2026-12
> (checked 2026-12-13).
>
> This is an opportunity assessment, not a roadmap commitment and not a new
> product headline. AeroLoop remains the independent auditor for air-quality
> data; any rewards work must strengthen that evidence product rather than
> distort it.

## The program

Kite × SERV Builder Rewards runs from **December 2026 through February 2027**.
A qualifying team can earn:

| Reward | Requirement |
|---|---|
| **5 USDC per month** | Merge at least one meaningful feature, fix or test into `main`, and post progress on X every two weeks |
| **15 USDC streak bonus** | Earn the monthly reward in all three months |
| **100 USDC Best Improvement** | Monthly winner picked by Kite and OpenServ; runner-up receives 50 USDC |

Published requirements:

1. Build with a **SERV Graph** and **Kite** — the page gives Kite Passport or
   x402 payments as examples — in a public repository with a licence.
2. Register the repository with Electric Capital's `open-dev-data` under the
   **KiteAI** ecosystem. Work counts only after Electric Capital merges the
   registration.
3. Each month, merge at least one meaningful feature, fix or test into `main`
   from a real personal GitHub account. README-only, whitespace, empty,
   version-bump and bot submissions do not count.
4. Post progress on X every two weeks, including the stack and a **SERV Graph
   screenshot**, tagging `@openservai` and `@GoKiteAI`.
5. Submit the month-end claim form shared by OpenServ.

## AeroLoop's fit

Strong pieces already exist:

- **SERV is central, not decorative.** [`../SUBMISSION-OPENSERV.md`](../SUBMISSION-OPENSERV.md)
  documents `serv-nano` and `serv-ultra` competing as correction proposers under
  byte-identical messages, scored on a hidden holdout with cost, latency and
  failure modes recorded.
- **The repo shape fits.** GitHub reports the repository as public, MIT-licensed,
  and using `main` as the default branch.
- **The product already has a natural paid endpoint.** `docs/vision.md` describes
  a pay-per-call "verify this sensor series" service as a plausible OpenServ/x402
  marketplace channel. That is a real buyer-facing audit artifact, not a feature
  invented only for rewards.
- **The improvement story is measurable.** Rolling holdouts, real sensor audits,
  rejected strategies and anchors give the monthly posts evidence rather than
  marketing copy.

## Gaps before it would qualify

1. **Explicit SERV Graph.** The current integration uses the SERV Reasoning
   endpoint. The rewards page asks for a SERV Graph and requires a graph
   screenshot in every progress post. Treat direct API use as insufficient until
   OpenServ confirms otherwise. The correction-proposal workflow needs a named
   graph in the OpenServ console, with the same bounded-input contract.
2. **Kite/x402 payment path.** x402 is currently a distribution hypothesis, not
   a shipped AeroLoop endpoint. The smallest honest implementation is a paid
   `verify this series` or audit-summary endpoint where payment gates access to
   the evidence artifact. Payment must never influence the verdict, holdout,
   trust status or reference-site qualification.
3. **Kite-specific ambiguity.** The rules say "Kite Passport or x402 payments";
   confirm whether any x402 rail qualifies or whether they expect Kite Passport /
   Kite-chain usage. If strict, add a narrow Kite Passport payer path to the same
   evidence endpoint rather than changing the audit engine.
4. **Electric Capital registration.** KiteAI registration in
   `electric-capital/open-dev-data` is not verified here; treat it as outstanding
   until the migration is merged.
5. **Operating cadence.** The owner must post the required X updates every two
   weeks and submit the monthly claim forms. The cash reward is small; the real
   value is distribution and contact with OpenServ/Kite.

## Smallest honest qualifying slice

If entered, keep the scope bounded:

1. Create one named SERV Graph for correction-proposal review, reusing the
   existing static system contract and bounded parameter space.
2. Ship one paid evidence endpoint for a sensor series audit summary, with a
   fixed small price and a free low-resolution/demo artifact so the public can
   still inspect the integrity model.
3. Register the repo under KiteAI and wait for the Electric Capital merge before
   counting work.
4. Use real product work for the monthly merge: rolling-holdout hardening,
   Breathe London ingestion, public deployment, or additional sensor/reference
   coverage — never cosmetic reward farming.
5. Post the stack and SERV Graph screenshot twice per month, then submit the
   claim form.

## Integrity constraints

- Payment gates access only; it never changes measurements, model scores,
  reference-site qualification, trust status, or whether a correction is kept.
- Free evidence must remain sufficient for the audit claims to be checked. A paid
  endpoint can package convenience, not truth.
- SERV failures stay explicit in run reports; a graph cannot silently alter the
  deterministic holdout gate.
- Hindcast, simulated and live pre-truth commitments keep their existing labels.
- Breathe London data keeps the required OGL v3 attribution on every surface.

## Decision rule

Enter only if the x402/Kite evidence endpoint and explicit SERV Graph can be
added without displacing the nearer product milestones: public deployment,
Breathe London ingestion, and the open tournament. Otherwise record the
evaluation and stop.
