# First outreach batch — trigger-based, ready to send (owner sends)

Status: **prepared 2027-01-02, nothing sent.** Sending is the owner's call
(repo convention). Evidence base:
[`../research/sales-cycle-consultancy-2027-01.md`](../research/sales-cycle-consultancy-2027-01.md)
— small named batches, trigger-timed first touch, multi-touch sequence,
judged on positive replies and pilot starts per batch, not volume.

## Before batch 1: deliverability (owner, one-time)

Checked 2027-01-02 (DNS + Resend/Cloudflare dashboards via ego-browser):
SPF present and merged (`v=spf1 include:_spf.mx.cloudflare.net
include:amazonses.com ~all`); DMARC present but `p=none`, no `rua`;
MX via Cloudflare (inbound routing). DKIM **does exist** for current
senders — corrected after dashboard review (an early selector sweep missed
them): Resend `resend._domainkey` (1024-bit, domain Verified in Resend,
legacy infra) and Routing `cf2024-1._domainkey` (2048-bit). No DKIM exists
for a *mailbox* path (none exists yet). Before any batch:

- Enable DKIM signing for the actual outbound path (Zoho, per below),
  verify alignment with a test send, then move DMARC `p=none` →
  `quarantine` (add an `rua` reporting address once the mailbox exists).
- Confirm which service physically sends `hello@persidian.com` mail —
  Cloudflare MX alone is inbound; do not assume.

An unauthenticated new domain is the fastest way to burn the list into spam.

## Tooling investigated 2027-01-02

- **Composio** (workspace `ungethe_workspace`, ego-browser session):
  wallet **$2.00** Instant credit, $0 spent; **no apps actually connected**
  ("No connected apps yet" — the sidebar Gmail widget is promotional).
  Sending via Composio therefore needs the owner to connect Gmail
  (Apps → Gmail → Connect, OAuth) in the dashboard first; agents can then
  act via MCP (`https://connect.composio.dev/mcp`), CLI, or SDK.
- **Sending path decision (verified 2027-01-02): do NOT cold-send via
  Resend.** Resend's Acceptable Use Policy states: "You are prohibited from
  sending unsolicited messages of any kind, including cold outreach,
  purchased lists, or scraped contact data," and Resend does not pre-approve
  use cases or grant exceptions. Suspension would also kill legitimate
  transactional sending (pilot appendix delivery to people who requested
  it). Resend free plan (3,000/mo, 100/day, 3 domains) stays for
  *solicited/transactional* mail only. Recommended architecture:
  1. **Zoho Mail "Forever Free" mailbox** for `hello@persidian.com`
     (owner constraint 2027-01-02: $0/month — Workspace seat rejected on
     cost). Verified Dec 2026: up to 5 users, 1 custom domain, 5 GB/user,
     $0; DKIM/SPF/DMARC supported with proper alignment, fixing the
     missing-DKIM gap above; DMARC `p=none` → `quarantine` after passes.
     MX moves from Cloudflare routing to Zoho (DNS stays on Cloudflare;
     Routing and a hosted mailbox cannot share MX). Free-plan catch: no
     IMAP/POP/SMTP for new signups — read/send in Zoho webmail/mobile app,
     which fits a 25/day personally-sent batch; Zoho Mail Lite
     (~$1/user/mo billed yearly) is the later unlock if programmatic
     sending is wanted. Cloudflare itself is **not** a free mailbox:
     Email Routing is inbound forwarding only (unlimited, free, no
     storage/webmail/replies from the domain address), and Email Sending
     on Workers Free may send only to *verified destination addresses you
     own* — arbitrary recipients need Workers Paid ($5/mo) and are
     transactional-only per Cloudflare's FAQ, so neither Cloudflare path
     carries cold outreach for free. Replies are read in Zoho; personal
     inboxes are never exposed.
  2. **Remove personal forwards/connections:** change the Cloudflare
     Email Routing destination for `hello@persidian.com` (currently the
     owner's personal Gmail) when MX moves; revoke/disconnect the
     previously connected personal Gmail (`ungethe@gmail.com`) in
     Composio and in Google Account → third-party access.
  3. **Resend domain records coexist** (its DKIM CNAME + bounce subdomain
     are separate selectors/hosts from Google's), so transactional pilot
     delivery can keep using Resend on the same domain. Note the shared
     domain-reputation trade-off; at 25/day with opt-out language this is
     acceptable, and an outreach subdomain is the later lever if volume grows.
- **Treg free APIs** (freeapi.now): real free tier, but per-category quotas
  (~900 calls/mo per people/company endpoint, 6,000 shared for some social
  endpoints — not a flat 10k). Getting a key requires sign-in
  (GitHub/Google/email code at treg.to/app); the CLI path is
  `curl https://treg.to/install.sh | sh` + `treg login` (browser code).
  People/Company/LinkedIn APIs could enrich Tier B and verify roles later;
  not run in this pass because no key exists yet and the list above was
  enriched from public team pages/LinkedIn instead. Treat any
  install-script execution as a trust decision for the owner.
- Warm gradually: batch 1 ≤25 sends/day 1, scaling only if bounce/complaint
  rates stay near zero.
- Send from a named person, not a role inbox, where a named lead exists.

## Batch 1 list — specialist dust-monitoring firms (Tier A)

Named-role targets are public where listed; no personal emails are invented
here — use the firm's published contact route (email where published,
otherwise contact form / LinkedIn to the named role).

| Firm | Public route | Named lead (verified 2027-01-02) | Personalisation hook |
|---|---|---|---|
| Air Dust Odour | info@airdustodour.co.uk (site footer) | **Malcolm Pounder**, CEnv MIAQM MIEnvSc, Founder — [LinkedIn](https://linkedin.com/in/malcolm-pounder-a1a23842) | Their published TAP tiers (190/250/500) and fixed-fee scheme framing; IAQM 2024 V2.2 discharge packages |
| Sysco Environmental | sales@sysco-env.co.uk (published) | **Tomas Gabor**, Managing Director — [LinkedIn](https://linkedin.com/in/tomas-gabor-sysco); team page at sysco-env.co.uk/about-us/meet-the-team | Their Section 61 boundary-monitoring offer; "before a complaint becomes a stop notice" |
| Alkali Consultants | via alkaliconsultants.com contact route | **Matthew O'Neill**, Divisional Director — Consultancy (head of consultancy, 20+ yrs UK air quality/monitoring) — team page Alkali | Their published £500–1,500/pt/mo deployment pricing — verification layer priced against it |
| ACP Environmental Consultants | via acp-consultants.com/contact-us | **Megan Tudor**, MIEnvSc MIAQM, Senior Environmental Consultant — [LinkedIn](https://linkedin.com/in/meganrtudor) | Their IAQM position-statement guidance page ("evidence to request before installation") — direct topical fit |
| Campbell Associates | via campbell-associates.co.uk/about-us | Technical Director "Ian" (team page; surname not published there); John Campbell, Director — [LinkedIn](https://linkedin.com/in/john-campbell-89282b36) | MCERTS DustSens + heated-inlet humidity pitch — our humidity-stratified error analysis is the complementary check |
| Construction Monitoring London | info@constructionmonitoringlondon.co.uk (published); quote form | No named lead found publicly (2027-01-02) — route to S61 monitoring lead via quote form | London/SE Section 61 dust+noise+vibration packages; GLA/NRMM schemes |
| Stansted Environmental | via stansted-environmental.com/contact-us; [LinkedIn company](https://uk.linkedin.com/company/stansted-environmental-services) | No named lead found publicly (2027-01-02) | Their published hire pricing (~£600/monitor/mo) and IAQM-aligned schemes |

Enrichment method: Parallel Search (advanced) 2027-01-02 against firm
team pages and LinkedIn public profiles. Only published emails are listed;
no addresses are guessed. Named-lead verification is the replier's job:
confirm role still current on the firm's team page before sending.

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
