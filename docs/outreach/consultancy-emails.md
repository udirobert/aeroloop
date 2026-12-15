# Consultancy / outreach email drafts

**Status: drafts only — nothing sent.** Sending is the owner's call. Replace
`[Name]`, `[Organisation]` and the signature before use; confirm each
recipient's role and preferred contact. Keep the public links current:

- Dashboard: https://aeroloop.fly.dev/
- Example verification appendix (PM10, NL sensor vs RIVM reference):
  https://aeroloop.fly.dev/appendix/sc:89661?species=PM10&format=html
- Architecture + integrity notes: https://github.com/udirobert/aeroloop

One email per recipient; do not paste the whole doc anywhere.

---

## 1. UK construction / demolition dust consultancy

**Subject:** Independent, pre-committed audit of your dust monitors — free pilot

Hi [Name],

I run AeroLoop, an independent auditor for air-quality data. For a site using
low-cost PM10 monitors alongside a reference-grade instrument, we produce a
per-device verification appendix: daily averages against the reference,
slope/R²/NRMSE, and a plain-language verdict — indicative against US EPA-style
sensor targets, explicitly not a certification.

What makes it different: every correction proposal is SHA-256 hashed and
anchored on Base (plus OpenTimestamps) *before* the period it predicts, so the
record can't be tuned after the fact. Rejected ideas stay in the record.

Would you have 30 minutes to see whether a pilot on one site is useful? If you
send a term of hourly PM10 data for one or two monitors plus the nearest
reference monitor, we'll run the audit and return the appendix for each device.

[Name]

---

## 2. Council environmental health / planning officer

**Subject:** Independent verification of dust-monitor data for planning conditions

Dear [Name],

Planning conditions on demolition and construction sites increasingly require
dust monitoring, but the data are usually self-reported. AeroLoop audits
low-cost monitors against reference instruments and publishes a verification
appendix per device and period, with each correction committed (hash-anchored
on Base) before the period it covers, so the audit trail can't be revised
after submission.

The output is indicative — we compare against US EPA-style sensor performance
targets and do not issue MCERTS certification — but it gives officers a
consistent way to see whether a site's monitor tracks the local reference and
whether it drifts over the contract.

If useful, I can run one of your existing sites through it at no cost so you
can judge the appendix format.

[Name]

---

## 3. Breathe London team

**Subject:** Independent audit layer for Breathe London sensor data

Hi [Name],

I run AeroLoop, an independent auditor for air-quality data. We already probe
reference sites empirically (≥75% of hours) and audit co-located low-cost
sensors against them, producing per-device verification appendices with
hash-anchored, pre-committed corrections.

I'd like to run the auditor over Breathe London sensor data against your
reference sites and publish the appendices with the required attribution
("Contains Breathe London data licensed under the Open Government License
v3.0", linking breathelondon.org). Any display or export of your data carries
that line.

Would you be open to a short call about the right use of the API/archive and
whether there is a preferred citation format? The pilot would be free and the
method fully documented.

[Name]

---

## 4. OpenServ / SERV

**Subject:** AeroLoop × SERV: auditable correction proposals in a public tournament

Hi [Name],

AeroLoop (independent air-quality auditor) runs a correction tournament where
several proposers — including SERV nano/ultra — get byte-identical prompts
built only from already-stored truth, and every proposal is hashed and
Merkle-anchored on Base before future truth arrives. We score on the future
window and keep the Reppo soundness gate; rejected proposals stay in the record.

We're preparing an entry for the SERV builder rewards program and would like to
confirm two things: the expected SERV Graph dependency/citation format, and
whether there's a recommended x402 payment path for a paid per-audit endpoint.
Public demo dashboard: https://aeroloop.fly.dev/

Could you point me at the current program requirements or the right contact?

[Name]

---

## 5. Low-cost sensor operator / manufacturer (NL or UK)

**Subject:** Free co-location audit of your sensors against a reference monitor

Hi [Name],

Your [model] sensors are deployed near [reference network] sites. AeroLoop is
an independent auditor: we score a sensor's 24-hour averages against the
nearest qualifying reference monitor (completeness, R², slope, NRMSE, drift)
and return a one-page verification appendix per device and period.

Two honest limits: the comparison is indicative against US EPA-style targets,
not a certification, and reference sites qualify by probing (≥75% of hours),
not by catalog metadata. Every correction we propose is hash-committed before
the period it covers, so the audit is reproducible.

If you share (or point us at) a device's hourly history, we'll return the
appendix free as a pilot.

[Name]

---

## 6. Academic air-quality group

**Subject:** Reproducible sensor-vs-reference audits with pre-committed corrections

Dear [Name],

We're building AeroLoop, an auditor that commits correction proposals as
SHA-256 hashes inside a daily Merkle root anchored on Base and OpenTimestamps
before the target period's truth exists, scores on that later window, and
records rejected strategies permanently. The scoring code (daily aggregation,
≥75% completeness, EPA-style indicative targets, drift heuristic) is open and
tested.

We're looking for one collaboration: a co-location dataset (sensor + reference,
hourly) where we can publish the full audit chain and let your group critique
the method. No exclusivity or data publication without your agreement.

Would that be worth a short conversation?

[Name]
