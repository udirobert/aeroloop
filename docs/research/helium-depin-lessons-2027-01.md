---
title: "Helium/DePIN lessons for the AeroLoop subnet"
date: 2027-01-02
mode: synthesis
context: AeroLoop Bittensor subnet (testnet NetUID 778) compared with Helium's incentive model and its 2025–2026 pivot. Decision implication for docs/bittensor-hackathon.md and the sequencing rule in docs/vision.md.
---

# Helium/DePIN lessons for AeroLoop

> **Sequencing rule: sell the proof first, tokenise the referee second.**
> Incentives reliably manufacture supply. They do not manufacture demand.
> Emissions must amplify buyer revenue, never substitute for it.

## Side-by-side

| | Helium | AeroLoop subnet |
|---|---|---|
| Supply incentivised | Physical hotspots at a location | Correction strategies run by miners (no hardware deployment) |
| Proof of real work | Proof-of-Coverage beacons witnessed by neighbouring hotspots | Commit-before-truth + hidden chronological holdout vs reference monitors whose truth arrives after the response |
| Reward | HNT emissions, increasingly usage-based after HIP-149 (Jul 2026) | TAO emissions via validator-set weights; testnet only so far |
| Demand side | Data Credits burned per GB (~$0.10/GB carrier payer rate since HIP-143, Jun 2026) | None on-chain yet. Buyer is off-chain: consultancy verification appendix / paid verify endpoint (vision.md "Who pays") |
| Anti-gaming | Denylist (spoofed locations/antennas, clustered/colluding hotspots) | Zero weight for zero improvement, duplicate grouping, median-window credit, rejected attempts preserved (v0.3) |

## What Helium's record actually shows

1. **Paying for coverage/availability produced supply theatre; paying for
   verified usage produced a network.** Helium IoT settled only **$17.7K of
   Data Credits in Q3 2026** (first full quarter at the ~$0.10/GB carrier
   rate) versus ~$700K from mobile carrier offload, on 6,977 TB of rewarded
   mobile data. HIP-149 (passed 2 Jul 2026) **ended Proof-of-Coverage** and
   moved rewards to a usage basis; HIP-150 added a dollar target floor
   ($0.05/GB, raised toward $0.08/GB) because purely token-price-linked
   earnings cannot be planned against. AeroLoop v0.3 already pays only for
   held-out improvement (`docs/bittensor-hackathon.md`, Incentive mechanism
   v0.3) — i.e. it is built like post-HIP-149 Helium, not original Helium.
   Keep it that way: no availability/participation rewards.
2. **Emissions ≠ revenue, on either chain.** Bittensor-wide for Nov 2026,
   subnet revenue (~$5.68M headline, ~$3.1M "hard") covered only ~32% (~17%
   hard) of the ~$17.8M emitted to miners. Helium's credible metric was the
   reverse ratio done honestly: Q1 2026 carrier-offload revenue covered
   145.1% of HNT emissions at the then protocol rate. **AeroLoop should
   publish a revenue-to-emissions coverage ratio per scored round** before
   any mainnet-emissions claim, and treat <100% as emissions farming theatre,
   however good the miner counts look.
3. **Gaming is rational behaviour, not an edge case.** Helium needed a
   denylist for mis-asserted locations/antennas and witness collusion
   because rewards followed self-reported metrics. AeroLoop equivalents:
   copycat/incumbent-repetition strategies, holdout leakage, validator
   collusion, and "lucky window" credit. v0.3 addresses the first three
   mechanically (duplicate grouping, commit-before-truth, median window);
   the validator-capture hole remains open — the current validator is the
   project itself. Until validators are independent parties, describe the
   subnet as a *competition mechanism with a central referee*, not as
   decentralised trust. Payloads/hashes/evidence bundles are replayable so
   third parties can re-score; that mitigates, it does not decentralise.
4. **Physical-layer spoofing was Helium's weakest axis; delayed third-party
   truth is AeroLoop's strongest.** A reference monitor AeroLoop does not
   control, publishing after miners commit, is materially harder to fake
   than peer-witnessed radio beacons. This is the one axis where AeroLoop
   should claim superiority plainly, with the evidence bundle as proof.
5. **AeroLoop has no Helium-style capex problem — and a missing layer.**
   Subjects (sensor.community, PurpleAir, Breathe London) are already
   deployed at sunk cost, so miners' labour is the only supply to buy.
   But nothing incentivises a sensor host to keep a device alive, sited, or
   co-located with a reference. Corrections cannot fix a dead sensor.
   If/when subject supply is the bottleneck (Singapore scan,
   `singapore-feasibility-2027-01.md`, is exactly that case), the fix is a
   data partnership first; a contributor-incentive layer (Reppo-datanet
   shape, vision.md) only if partnership economics fail.

## Implications (binding on subnet/vision docs)

- **No mainnet-emissions scaling claim** until (a) ≥1 paying buyer for a
  verification appendix or paid verify call at a stated price exists, and
  (b) a scored round publishes its revenue-to-emissions coverage with the
  same honesty as the score evidence (unmatched burns/fees labelled, not
  counted as customer revenue).
- **Predictable miner economics beat headline emissions.** Following
  HIP-149/150, any future reward rule should consider a buyer-funded floor
  per verified correction (denominated in the buyer's currency) with
  emissions as upside — a separately versioned mechanism, tested on fresh
  commit-before-truth rounds, never retrofitted to frozen rounds.
- **Independent validators are a product requirement, not polish,** for any
  "decentralised referee" claim to a buyer or judge. Until then, the honest
  claim is: open competition, replayable scoring, single operator.
- **Sensor-host incentives are out of scope** for the subnet commodity
  (verified correction/validation). Treat subject supply as partnerships
  and public networks, per `docs/vision.md` first/second markets.

## Sources (checked 2027-01-02)

- Blockworks, Helium Tokenholder Report Q3 2026: $718K Data Credits settled
  ($700K mobile, $17.7K IoT); HIP-143 payer rate ~$0.10/GB; HIP-149 ended
  Proof-of-Coverage, usage-based rewards; HIP-150 deployer floor/multipliers.
- Blockworks, State of Helium Q1 2026: carrier-offload revenue-to-emissions
  coverage 145.1% (at $0.50/GB protocol rate — rate caveat applies).
- Messari/Blockworks, State of Helium Q4 2024: PoC reward decay with density;
  IoT data-transfer Data Credit burn of only a few hundred USD/day.
- Helium docs, IoT denylist: mis-asserted locations/antennas, clustered
  forwarders, collusion as named gaming modes.
- Bittensor docs (emissions): subnet allocation 18% owner / 41% miners /
  41% validators-stakers.
- SubConnect Bittensor Revenue Index via AI Token Insights (3 Dec 2026):
  Nov 2026 revenue $5.68M headline vs $17.8M miner emissions (~32%; ~17%
  hard-revenue basis). Registration fees and unmatched burns are not
  recurring customer revenue.
