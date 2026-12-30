# Competitive showcase analysis — what air-quality platforms prove vs what AeroLoop proves

Date: 2026-12-30. Method: comparative reading of competitor marketing surfaces and
platform documentation (Clarity, EarthSense, Kunak, Aeroqual, Sensorbee, EMSOL,
PurpleAir/EPA) against AeroLoop's public evidence pages. Marketing surfaces
understate internal practice; the comparison is about *what is publicly
showcased*, which is itself the strategically interesting object.

## What each provider showcases

| Provider | Showcases | What "proof" means there |
|---|---|---|
| Clarity | Network scale, dashboard, OpenMap, "decision-grade accuracy" via patented proprietary Remote Calibration | Accuracy as a claim about a black-box method; raw data available via API but "not recommended for public consumption" |
| EarthSense | All-in subscription: hardware + calibration cartridges + MappAir model + MyAir + in-house data scientists | Proof is the bundle; no public accuracy evidence |
| Kunak | Certificate wall: MCERTS, EPA/600/R, CEN/TS 17660 Class 1, KOTITI Grade 1 — tagline "reliable data must be proven" | Type-level certification: one unit passed a controlled campaign once |
| Aeroqual Dust Sentry | First MCERTS nephelometer, SCAQMD Rule 1466, 2-min data, ruggedness | Certification plus operational specs; no failure ever shown |
| Sensorbee | MCERTS + SMS/email alerts before the 190 µg/m³ breach; automated report scheduling; dust+noise+vibration in one solar station | Proof is the alert/reporting workflow; accuracy inherits the certificate |
| EMSOL | Real-time monitoring + visual evidence (cameras capturing the pollution source); "You build. We handle the compliance." | Proof is enforcement/attribution evidence, not measurement quality |
| PurpleAir/EPA | The map, crowd scale; EPA applies its own correction for AirNow | Institutional reputation, applied by a non-selling third party |
| AeroLoop | Commit-before-truth timestamps, holdout scores, expandable verification index, rejected strategies, stamped "the correction lost at every site" | Deployment-level, continuous, falsifiable proof |

## The reasoning underneath

1. **You can read the business model off the proof granularity.** Type-level
   evidence (one unit, one campaign) is the maximum proof compatible with
   selling hardware at scale. Per-deployment proof would sometimes show
   failures, which a sales surface cannot afford. Certification is the
   economically optimal evidence for a hardware seller: expensive enough to be
   a moat, coarse enough never to embarrass a specific deployment.
2. **The IAQM position statement (Sep 2025) is the crack in the wall.** The
   professional body says MCERTS/PAS 4023 do not guarantee suitability near
   the 190 µg/m³ action level — the exact concentration these sensors exist
   to measure. The industry's proof and use-case are mismatched, and the
   industry knows it. No vendor can fill that gap without undermining their
   own narrative.
3. **Calibration-as-a-free-feature exists because correction quality is
   unauditable.** Opacity hides variance, not incompetence: sometimes the
   correction works, sometimes not, and the vendor prefers you never know.
4. **Compliance buyers purchase workflow, not measurement quality.** Sensorbee
   prices the pitch in *consultant hours saved* (10–15/week on report
   generation); the deliverable is literally called "audit-ready reports" for
   Section 61 / BS 5228 / BS 7385. EMSOL sells full outsourcing: "You build.
   We handle the compliance."
5. **The evidence buyers actually pay for is attribution and defense in
   disputes.** EMSOL's visual evidence answers "was it my site?" — the
   question that matters when a complaint or council action lands. Their
   pitch: "the evidence trail when something needs defending." Verification
   slots exactly here: holdout-scored corrections plus a rejected-strategy
   record are defense-grade evidence — proof you did not tune to look
   compliant.
6. **Only a verifier can afford honesty.** Every negative result AeroLoop
   publishes increases the value of its positive results; every negative
   result a vendor publishes decreases sales. The honesty is structural, not
   moral, and copying it requires abandoning the hardware margin.
7. **The EPA/PurpleAir exception proves the rule.** The market routes around
   vendor self-certification whenever a free independent alternative exists —
   but the EPA operates at national-model granularity for US consumer PM2.5,
   not per-deployment UK construction PM10.

## Implications for AeroLoop positioning

1. The negative space is defensible: the evidence surface cannot be imitated
   without cost to the imitator's sales narrative.
2. Certification is a complement, not an enemy: "certification validates the
   type; continuous verification validates the deployment." CT4CA vendors are
   potential partners — independent verification is what they need for
   regulatory acceptance.
3. Verification must ride inside artifacts buyers already produce (the
   consultancy's monthly dust report, the dispute-defense pack), not ask
   anyone to buy evidence for its own sake.
4. The showcase gap is itself the pitch: certificate wall vs verification
   index, side by side — "they show what one sensor did in a test once; we
   show what yours did last month, near the action level, failures included."
5. Error conditional on concentration is the analysis the IAQM gap calls for
   and nobody publishes: does error grow as concentrations approach the
   action level? Even below 190 µg/m³, the shape is informative.

## Sources

Vendor sites and documentation as linked in queries run 2026-12-30 (clarity.io,
earthsense.co.uk, kunakair.com, aeroqual.com, sensorbee.com, emsol.io);
IAQM position statement and market context as cited in
`positioning-2026-11.md` findings 1–3.
