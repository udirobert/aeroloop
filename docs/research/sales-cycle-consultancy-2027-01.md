---
title: "Sales cycle and landing-page design for dust-monitoring consultancies"
date: 2027-01-02
mode: research
method: Parallel Search API (advanced mode), five query groups run 2027-01-02; vendor benchmark sources flagged where transfer to this buyer is imperfect.
context: Substantiates the /consultancies page spec and pilot design in discussion 2027-01-02. Pricing anchor £95/pt/mo remains a hypothesis to test in calls.
---

# Sales cycle research — consultancies as buyers

## Bottom line

The approach survives contact with evidence, with three corrections:

1. **Outbound is right, but only trigger-based, small-batch, named-account
   outbound.** List quality and timing dominate copy.
2. **A free pilot is dangerous unless structured.** End date, written
   success criteria, a named economic buyer, and procurement started in
   parallel — or the pilot becomes a permanent free tier.
3. **Publish a price anchor, not a rate card.** Buyer-survey evidence
   favours visible pricing; pricing-page behaviour data shows full
   transparency filters to only those who already know they can afford it.
   For a pilot-start page (not self-serve checkout), a starting point is
   the supported middle.

Expected cycle to first paid point: **~3–6 weeks** (see §1), dominated not
by our delivery speed but by sponsor identification and vendor onboarding.

---

## 1. Sales-cycle length at AeroLoop's deal size

A consultancy buying at £95/pt/mo lands at roughly £11K/yr (5 sites × 2
points) to £45K/yr (20 sites × 2 points) — in USD terms the $10–50K band.

- Revspire CRM benchmark (~40 B2B companies, 2026): won deals under $10K
  close in a **median 20 days**; $10–50K in **45 days**; above $50K in 90
  days. Win rate falls from 35% ($10–20K) to 30% (>$100K) [1].
- A synthesis of CRM datasets (939 B2B companies; 655K opportunities)
  gives the same shape: under $15K/yr → 2–4 weeks; $15–50K → 1–2 months
  [2]. Treat as corroboration, not independent measurement.
- Transfer caveat: these are SaaS benchmarks. A consultancy purchasing a
  verification layer can often **pass the cost through to the project /
  developer** under the monitoring budget, which can shorten economic-buyer
  approval relative to a headcount-cost purchase — or lengthen it if it
  needs a framework-rate change. Either way, plan on the 45-day band, not
  the 20-day band, for the first logo.

Design consequence: the page and pilot must be built to *compress the
45 days* by doing week-1 work (sponsor naming, success criteria,
procurement pack) inside the first call, not after a successful pilot.

## 2. Outbound: list and timing beat copy

- Targeted outbound to 40–60 named accounts with tight ICP criteria and
  per-account research: **personalised emails reply at 17–18% vs 7–9% for
  generic sends** (multiple sources summarised 2026) [3]. Hunter's
  31M-email data: tight sequences of 21–50 recipients reply at 6.2% vs
  2.4% for sends of 500+ [3].
- Signal-triggered sequences anchored to a verified buying event earned
  **3.2× the positive-reply rate** of static lists (142,800 sequences,
  medtech — transfer with care) [4]; reply rate peaked (11.4%) when first
  outreach landed **within 24 hours** of a public filing/leadership move [4].
- Recent-launch/event lists drew **4.0× the positive replies per send** of
  plain firmographic lists (5.59M sends, 416 companies) [5].
- Across 214 campaigns (~250K prospects), best-vs-worst differed ~100× in
  meetings per prospect, and "the variable that moved wasn't copy… the
  list sets the ceiling" [6].

Design consequence for AeroLoop: the prospecting unit is not "UK
consultancies" but **trigger lists** — planning-portal consents with dust
conditions / Section 61 monitoring requirements, IAQM member firms with
recent relevant appointments, monitor-supply tenders. Send in batches of
25–50, first touch within days of the trigger, multi-touch (email +
LinkedIn + call). Measure positive replies per trigger batch; do not
scale volume to dilute targeting.

## 3. Pilots: structure is the sale

Consistent across sources, including fieldwork on startup–corporate pilots:

- "A pilot with no end date and no written success criteria is a free
  trial, not a sales process… name the economic buyer before you start; a
  champion with no budget authority cannot convert; start pricing and
  procurement in week one" [7].
- Pilots stall mainly because the problem is real but not urgent, or the
  champion has no path to budget [8]. A technically successful pilot with
  neither property still produces no decision.
- Payment is a *signal* of the real condition (budget, onboarding, named
  ownership becoming real simultaneously), not the condition itself: one
  studied programme converted at 40% with an entirely unpaid pilot by
  clearing the procurement route in advance [9].
- Enterprise fieldwork puts the stark version at <1% of startup-corporate
  projects reaching market when these conditions are absent [9] — treat
  the number as a warning, not a UK-consultancy base rate.

Design consequence — the pilot offer must carry, on the page and in the
first call:

| Element | AeroLoop-specific form |
|---|---|
| End date | Retrospective pilot: appendix within 5 working days of complete data; decision call booked at kickoff |
| Success criteria (written) | Verdict reproducible from raw data (recompute command in bundle); ≥75% paired hours or an honest no-verdict; delivered inside the consultancy's monthly-report cycle |
| Named sponsor + economic buyer | Technical champion *and* the person who can approve £95/pt/mo pass-through — identified in call 1 |
| Procurement in parallel | Insurance/DPA/terms pack offered in week 1, not after success |
| Pre-agreed conversion | £95/pt/mo project-term price agreed *before* data flows, so success triggers signature, not a new negotiation |

Our structural advantage: a **retrospective** pilot needs no 30-day
waiting period — value lands in days. The page should say so; it converts
"free pilot" from open-ended commitment into a dated, bounded test.

## 4. Buying committee: design the page for the forward, not the click

The first reader is rarely the approver. Page structure should answer, in
order, the questions each committee role brings (a pattern documented
across B2B landing-page practice [10]):

- **Finds/evaluates (air-quality consultant):** "Does this solve my
  near-190 problem?" → IAQM gap + example appendix above the fold.
- **Uses (consultant producing the monthly report):** "Easier or harder?"
  → appendix format inside their report; data spec they control.
- **Verifies (QA/technical lead):** "Can I trust/reproduce it?" →
  evidence class labels, hash-pinned payload, recompute command, losses
  published.
- **Approves (director/commercial):** "What does it cost, what are the
  terms, what procurement do you need?" → price anchor beside the CTA,
  pilot terms, onboarding pack available.

Generic enterprise stakeholder counts (7–16 people per deal in some
surveys) do **not** transfer to a 20–200-person consultancy; expect a
committee of two or three. Design for the forward reaching the second of
them, which is exactly the `/consultancies` page's job.

## 5. Landing-page and pricing evidence — with its tension intact

- First screen for one buyer: name the role/industry, state the pain in
  the buyer's words, payoff on the button; use countable proof (a real
  operating number/artifact) over testimonials [11].
- Show product before price; publish a price or starting point if you
  can. In TrustRadius's survey of 2,185 technology buyers (2022), **71%
  said visible pricing would make them more likely to buy** [11].
- Counter-signal, honestly noted: on pricing *pages*, HockeyStack
  observes transparent pricing converting at 2.8% vs 4.6% opaque — their
  interpretation is that opaque pages harvest curiosity clicks while
  transparent pages convert only visitors who already know they can
  afford it [12]. Reconciliation for AeroLoop: this page's goal is
  **pilot starts from named accounts**, not self-serve pricing-page
  conversion. A single anchor ("pilot free; then £95/pt/mo on project
  term") removes the affordability unknown for the forwarded reader
  without publishing a full rate card.
- RCT-synthesis (Agents In Motion): levers with measured effects remove
  effort or doubt — faster first screen, concise scannable text, terms
  beside the button [13]. Deceptive patterns (hiding terms) were excluded
  from their grade-A set on ethical grounds — consistent with AeroLoop's
  claims discipline.
- Measurement warning: at 100–1,000 visitors/week, A/B tests detect only
  ~18–114% lifts within three months [13]. This page will see far less.
  **Do not A/B test it.** Judge it on positive replies per trigger batch
  and pilot starts per consultancy approached — qualitative, source-tagged.

## What this changes vs the earlier spec

1. Pilot section of the page gains the **success-criteria + named-sponsor
   + procurement-in-parallel** commitments (not just "send data, get
   appendix").
2. Pricing line becomes **anchor + pilot terms**, with the conversion
   price pre-agreed in the pilot — not a rate card.
3. Outreach is specified as **trigger batches of 25–50 with 24–72h
   first-touch**, measured on positive replies; the email drafts should
   reference the specific trigger (consent/condition) where one exists.
4. Page success metric is **pilot starts per batch**, not visits.

## Sources

[1] Revspire, B2B SaaS Win Rate & Sales Cycle Benchmark (2026), CRM data
from ~40 companies: https://www.revspire.io/research/b2b-saas-win-rate-sales-cycle-benchmark
[2] Barberis, Sales Cycle Length benchmarks synthesis:
https://lucabarberis.com/resources/playbooks/sales-cycle-length
[3] Union Square Consulting, What's Working in Outbound in 2026
(summarising Hunter 2026 31M-email data):
https://unionsquareconsulting.com/newsletter/whats-working-in-outbound-in-2026
[4] Openpipe Health, signal-led outbound in medtech (142,800 sequences):
https://openpipe.health/benchmark-signal-led-outbound
[5] Carroway Research, cold-email trigger lists (5.59M sends):
https://carrowayresearch.com/reports/cold-email-triggers
[6] RevPack, 214 cold-email campaigns / ~250K prospects:
https://www.revpack.co/blog/state-of-b2b-outbound-2026
[7] Stackmatix, How to Convert Free Pilots into Paid Contracts:
http://www.stackmatix.com/blog/pilot-to-paid-conversion-startups
[8] HydroKnowledge, Moving a Water Tech Pilot to a Contract:
https://hydroknowledge.com/insights/pilot-to-procurement-moving-water-technology-deals-forward
[9] PastBehavior Fieldwork, startup-to-corporate pilot conversion:
https://pastbehavior.com/what-makes-a-startup-to-corporate-pilot-turn-into-a-customer
[10] Kippler, B2B landing page best practices (committee-role page map):
https://kippler.ai/blog/b2b-landing-page-best-practices
[11] Founder Decisions, landing pages that convert (citing TrustRadius
2022 buyer survey, n=2,185):
https://founderdecisions.com/library/gtm/landing-page-that-converts
[12] HockeyStack Labs, State of Pricing, Demo, and Case Study Pages:
https://hockeystack.com/lab-blog-posts/state-of-pricing-demo-case-study-pages
[13] Agents In Motion, landing-page conversion RCT synthesis:
https://www.agentsinmotion.ai/research/landing-page-conversion
