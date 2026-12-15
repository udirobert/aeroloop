# Kaggle — Squares in Squares

**Competition:** [Squares in Squares](https://www.kaggle.com/competitions/squares-in-squares)
**Prize:** $50,000 · **Final deadline:** 2027-07-18 · Playground (no medals, real prize money)

## Task

For every n = 1…1,000, pack n unit squares (rotations allowed) inside the
smallest containing square possible. Score = Σ(L/√n − 1), **lower is better**.
Submission is a CSV of every square's x, y, angle — **not a code competition**.
Validity is strict floating-point: no two squares may overlap.

## Why AeroLoop

AeroLoop's entire design is *verified improvement with an audit trail*: it
proposes corrections, proves them on held-out data it never tuned on, and keeps
a record of rejected ideas too. Square packing is the same shape: propose a
packing → verify (overlap check) → keep only certified → log everything.

The known winning meta-strategy (public packomania results + field reports) is
merging the best public packing per n, then incremental search. AeroLoop's
trust engine maps directly onto "certified merge with safety margin."

## Workstreams

1. **Validator first** — strict no-overlap checker with safety epsilon, run
   locally before anything is submitted. This is the AeroLoop audit-trail role.
2. **Seed packings** — exact/near-exact known results for small n; grid and
   spiral constructions as fallbacks for large n.
3. **Certified merge** — harvest public notebooks/outputs, per-n take the
   smallest valid packing, re-verify with margin, emit CSV.
4. **Stochastic search** — simulated annealing / basin hopping per n on Modal,
   targeting the n values with the worst L/√n − 1 contribution.
5. **Submission cadence** — field moves daily; schedule re-merges and resubmits
   through July 2027.

## Submission path

CSV upload via Kaggle (Playground). No notebook rerun — the artifact is data.

## Timeline

- Now: validator + baseline merge → first valid submission.
- Dec–Jun: continuous certified-merge + search loop.
- Jul 2027: final merge before the Jul 18 deadline.

## Strategy (grounded in kytos VCC 2026 postmortem)

- **Certified merge = meta-analysis.** Per-n best-of-field with overlap
  verification is the inverse-variance weighting analog: combine public
  sources with precision (safety margin) weighting. This is the highest-value
  workstream — exhaust it before stochastic search (the Track-2 lesson:
  don't GPU-search while merge gains remain).
- **Score decomposition is explicit.** Per-n contribution L/√n − 1 ranks where
  the points are; target worst contributors first.
- **Harvest all public outputs.** Every public notebook/packing is a source —
  the 222-datasets lesson. Field moves daily; scheduled re-merge is the loop.
- **Pinned validator.** Strict-float no-overlap check with safety epsilon,
  run locally on everything — the scorer-mirror discipline. Never submit
  unverified.
- **Long-runway protocol.** Dated facts, one place; this is a 8-month comp —
  the run-registry pattern (one folder per experiment) keeps it honest.
- **Cut fast:** stochastic search only earns compute after merges plateau.

## Research findings (Tavily sweep, 2026-11-22)

**Prior art:**
- **Packomania** (Erich Friedman) — the canonical repository of best-known
  packings; survey papers: *"Packing Unit Squares in Squares: A Survey and
  New Results"* (Combinatorics Surveys ds7) and *"Efficient packings of unit
  squares in a large square"* (UCSD). Known constructions for small n and
  asymptotic results for large n.
- **EventCompute packomania** — certified-packing challenge; their
  certify-then-ship pipeline is the same pattern AeroLoop needs.

**Live Kaggle discussion (comp-specific, active):**
- Teams are sharing concrete techniques — e.g. "deep pit flips — exhaustive
  tilts" — in the strategy threads. **Monitor discussions/weekly; the field
  converges on shared tricks fast.**
- ⚠️ **Rules nuance spotted:** discussion asks whether a prize-eligible final
  submission may retain unchanged packing coordinates from a publicly shared
  notebook (Rule C.14a). **Read the rules on coordinate reuse before building
  the merge pipeline** — it may constrain the certified-merge strategy.

## Compute placement (space-constrained Mac)

This Mac is storage/compute constrained — **packing search and validation
run remote** (Modal; Nebius for GPU-accelerated stochastic search if it ever
earns compute). Local = validator unit tests on small n, CSV assembly, docs.

- **Remote:** certified-merge pipeline over public outputs, per-n packing
  search, batch no-overlap validation across all 1,000 n, geometry kernels.
- **Local OK:** the strict overlap validator itself (it's light), single-n
  packing inspection, submission CSV generation.
- Store per-n best packings + certificates on a Modal volume — the merge
  step reads them, never recomputes.

## Publication phases (competition-IP boundary)

AeroLoop's whole thesis is audit-trail transparency, so the temptation is
to publish the packing log live — but **publication timing interacts with
the rules here**, unlike the other comps.

| Phase | Public | Private/local |
|---|---|---|
| **During comp** | Techniques and validator design are safe to discuss (Kaggle norms encourage it — see the active strategy threads). Per-n *scores* and merged packings are your edge — keep the registry private | Per-n best packings, certificates, merge decisions, score deltas |
| **At submission** | The CSV submission is coordinates only — no methodology disclosure required | Nothing extra |
| **Post-comp** | The certified-merge pipeline + packing log is AeroLoop's "certified optimizer" payoff — publish then | Nothing |

⚠️ **Rules interaction (from research findings):** Rule C.14a is being
debated in the comp discussions re: retaining unchanged coordinates from
public notebooks. **Before any public sharing of packings or merging
public outputs, resolve that question** — publishing your packings could
itself create a rules question about derivative submissions. Also note:
publicly sharing a packing *before* you submit it lets others copy it —
the merge strategy depends on information asymmetry.

## Evolution

AeroLoop gains a "certified optimizer" module: propose → prove on held-out →
keep-or-reject with receipts. The same engine later applies to any
verify-then-ship numerical search, and the packing log doubles as public
build-in-public content.
