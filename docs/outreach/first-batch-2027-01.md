# First outreach batch — trigger-based, ready to send (owner sends)

Status: **prepared 2027-01-02, nothing sent.** Sending is the owner's call
(repo convention). Evidence base:
[`../research/sales-cycle-consultancy-2027-01.md`](../research/sales-cycle-consultancy-2027-01.md)
— small named batches, trigger-timed first touch, multi-touch sequence,
judged on positive replies and pilot starts per batch, not volume.

## Before batch 1: deliverability (owner, one-time)

- Confirm SPF/DKIM/DMARC authentication on the sending domain
  (`hello@persidian.com`) before any batch. An unauthenticated new domain
  is the fastest way to burn the list into spam.
- Warm gradually: batch 1 ≤25 sends/day 1, scaling only if bounce/complaint
  rates stay near zero.
- Send from a named person, not a role inbox, where a named lead exists.

## Batch 1 list — specialist dust-monitoring firms (Tier A)

Named-role targets are public where listed; no personal emails are invented
here — use the firm's published contact route (email where published,
otherwise contact form / LinkedIn to the named role).

| Firm | Public route | Target role | Personalisation hook |
|---|---|---|---|
| Air Dust Odour | info@airdustodour.co.uk (site footer) | Malcolm Pounder, CEnv MIAQM (named sign-off on their monitoring pages) | Their published TAP tiers (190/250/500) and fixed-fee scheme framing; IAQM 2024 V2.2 discharge packages |
| Sysco Environmental | sales@sysco-env.co.uk (published) | Boundary monitoring lead | Their Section 61 boundary-monitoring offer; "before a complaint becomes a stop notice" |
| Construction Monitoring London | info@constructionmonitoringlondon.co.uk (published) | S61 monitoring lead | London/SE Section 61 dust+noise+vibration packages; GLA/NRMM schemes |
| Alkali Consultants | via alkaliconsultants.com contact route | Air quality lead | Their published £500–1,500/pt/mo deployment pricing — verification layer priced against it |
| ACP Consultants | via acp-consultants.com | Construction monitoring lead | Their IAQM position-statement guidance page ("evidence to request before installation") — direct topical fit |
| Stansted Environmental | via stansted-environmental.com | Monitoring lead | Their published hire pricing (~£600/monitor/mo) and IAQM-aligned schemes |
| Campbell Associates | via campbell-associates.co.uk | DustSens / S61 lead | MCERTS DustSens + heated-inlet humidity pitch — our humidity-stratified error analysis is the complementary check |

Expand Tier A to 25–50 by adding IAQM-member specialist firms from the
IAQM directory and firms named on recent planning-portal consents (below)
until the batch holds 25–50 names. **Do not dilute below that quality bar
to hit a number.**

## Trigger sources (refresh weekly; first touch within 24–72h of trigger)

1. **Planning portals** — new consents / CEMP discharges whose conditions
   require PM10 boundary monitoring (search council portals for
   "dust monitoring" + "Trigger Action Plan" / Section 61 prior consents).
   The trigger sentence in the email names the consent (reference + site).
2. **IAQM 2024 framework publications** — new Medium/High-risk project
   classifications near sensitive receptors.
3. **Tender/award notices** for boundary monitoring schemes.

Signal-triggered outreach earned ~3.2× the positive-reply rate of static
lists in the (healthcare) benchmark; treat timing as the lever, not a
promise of the multiplier here.

## Sequence per prospect (4 touches, then park 90 days)

| Day | Touch | Content |
|---|---|---|
| 0 | Email | Trigger sentence + example appendix link + `/consultancies` link. Subject per template in `consultancy-emails.md` #1. |
| 3 | LinkedIn connection/message | One line: "sent the appendix example; happy to run one of your sites' monitors free, retrospectively" |
| 7 | Bump email | One concrete artifact: worst-day/best-day pair from the dossier (67.7 vs 37.1 µg/m³, 8 Nov) + "the pilot is the 30-day version of this, on your data" |
| 14 | Break-up | "Closing the loop — if a private retrospective pilot on one device is useful this quarter, reply with the Step 1 checklist from /consultancies. If not, no follow-ups." |

## UTM convention (funnel attribution)

All links in batch emails carry parameters the funnel sanitiser accepts
(lowercase `a-z0-9 ._-:`):

- Page link: `https://aeroloop.fly.dev/consultancies?utm_source=batch1-specialists&utm_campaign=jan27-s61`
- Per-trigger variants: `utm_campaign=jan27-<portal>-<ref>` (e.g. `jan27-hackney-2026-xxxx`)
- Appendix link stays clean (it's the proof artifact, shared onward; the
  page link carries attribution)

Check `GET https://aeroloop.fly.dev/api/funnel` daily during the batch.
Learning thresholds (internal, not forecasts): ≥3 positive replies from
batch 1 = list/trigger approach works, scale the trigger ritual; 0 views
in 48h = deliverability problem first, copy second.

## Tier B (separate batch, later): sensor vendors as channel

Sensorbee, EMSOL, Clarity-type vendors need independent verification for
tenders (CT4CA logic in `../vision.md`). Different email (operator/
manufacturer template #5 in `consultancy-emails.md`), different claim
(partner, not prospect). Do not mix into batch 1.

## Independent validator invitation (parallel track, 2–3 sends)

Send the academic/technical template (#6) to 2–3 named technical contacts
with this specific ask: independently re-run the cold judge path
(`docs/bittensor-judge-quickstart.md` — offline verifier 10/10, live
check-chain recheck, no wallet needed) and tell us where it breaks.
A completed external replay is the evidence that upgrades our honest
label from "open competition, single operator" to "independently replayed".
