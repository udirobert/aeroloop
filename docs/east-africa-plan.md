# East Africa page: plan

Written 29 December 2026. Revised the same day after the first Uganda dataset
probe. Status: evidence probe done; no audit verdict and nothing public built.

## Goal

One public link, in English, that lets someone in East Africa see and feel why
independent checks on air sensors matter. It should need no explanation in the
message that carries it.

## The line we can honestly say today

> Cheap sensors carry much of East Africa's air-quality picture. Independent
> checks make them worthy of trust.

AeroLoop has **not** completed an East African audit. The page must say so. Its
completed audits so far come from London and the Netherlands. Uganda is now the
first evidence lead, not yet a verdict.

## First evidence lead: public Uganda data

The first probe is
[`submission/evidence/uganda-mendeley-airqo-probe-2026-12-29.json`](../submission/evidence/uganda-mendeley-airqo-probe-2026-12-29.json),
produced by `backend/uganda_mendeley_probe.py`. It downloads only the public
CSVs for Mendeley dataset `r3hgnrb73w`, verifies their hashes against Mendeley's
public metadata, finds low-cost sites near the BAM-1022 reference site, and
compares dataset versions 1 and 2 against reference PM2.5.

What the probe shows:

- The licence is CC BY 4.0 and all downloaded file hashes match Mendeley's
  metadata.
- The reference series is `site_88`, a Met One BAM-1022 record with 3,363
  usable hourly PM2.5 values from 4 July to 31 December 2020.
- In version 1, `site_88` has exactly the reference coordinates and 3,078
  overlapping reference hours. Its hourly MAE against the BAM is 14.806 µg/m³
  with +14.500 µg/m³ bias.
- In version 2, the same site has 3,074 overlapping hours. Its hourly MAE is
  3.593 µg/m³ with −0.348 µg/m³ bias.
- Version 2 is explicitly labelled calibrated. Version 1 is not labelled
  calibrated and appears to be the pre-calibration or less-processed series,
  but that provenance is **unconfirmed**. Do not call it raw in public until
  AirQo or Makerere confirms it.
- Version 2 is not independent validation of AirQo's calibration: the published
  calibration work used BAM-collocated data overlapping this period/network.
  Treat it as vendor/network-calibrated output with that circularity caveat.
- The probe's EPA-style trust status is `unfit` for both versions at `site_88`.
  For version 2 the only failed check is completeness (123 valid days over a
  169-day span, below 75%); its accuracy metrics are otherwise strong. For
  version 1 both completeness and error fail. This distinction must be visible;
  "unfit" here does not mean the calibrated series is inaccurate.
- The reference file has no PM10 column. This is a PM2.5 evidence lead only and
  says nothing directly about construction PM10.
- A fixed chronological diagnostic now fits only a scale+bias correction on the
  earliest paired rows and evaluates it on later rows. At `site_88`, using the
  earliest 20% as tune data reduces later-holdout hourly MAE from 13.816 to
  6.003 µg/m³; at 50% from 13.165 to 5.898; at 80% from 13.027 to 5.664.
  Version 2 is better on the same holdouts (about 3.4-3.7 µg/m³ MAE), but
  remains circular/in-sample context rather than independent validation. This
  controlled baseline is evidence that the version-1 signal is correctable, not
  an AeroLoop verdict or a claim about AirQo's production model.

The probe also exposed data-quality questions that must stay in the audit
trail:

- Version 1 contains exactly identical series under `site_88` and `site_105`.
  They may be duplicate metadata or the same physical device; they are not two
  independent sensors.
- Version 2 shifts some site coordinates by hundreds of metres (`site_88` moves
  to about 426 m from the reference coordinates; `site_62` to about 615 m).
  Candidate selection currently uses version-1 coordinates. Ask which
  coordinate vintage is correct before claiming exact collocation distances.

## Data acquisition order

1. **Finish the Uganda verification.** Confirm with AirQo/Makerere whether
   version 1 is raw dual-PMS5003 output or an intermediate processed series,
   and ask about the duplicate/coordinate metadata. The reproducible
   time-split diagnostic already exists; extend it only after provenance and
   metadata questions are answered.
2. **Ask the University of Nairobi/GEOHealth team for the 2024 collocation
   data**, but do not make that email the critical path. The EGU abstract is a
   useful lead, not validated evidence: the abstract was withdrawn after a
   no-show. The institutional contact in the 2024 Nairobi paper is
   `nicholas.oguge@uonbi.ac.ke`; GEOHealth also has a formal data-sharing
   process.
3. **Ask REMA/HELTH about `GITEGA_COLOCATION`.** Rwanda may have a useful
   RAMP/reference pair, but the portal requires login/access approval and raw
   data availability is unknown.
4. **Use the AirQo API only if the public/partner route is insufficient.** The
   free tier exposes only roughly the last seven days of calibrated data. Raw
   and historical data are paid-tier features; do not pay without explicit
   approval.
5. Keep `sensors.AFRICA` as context or a low-cost inventory source, not an
   audit source, because no paired reference monitor is available there.

For the Nairobi request, ask for a precise data pack: raw low-cost readings,
BAM hourly readings, species/inlet configuration (especially PM2.5 versus
PM10), timestamps/timezone, temperature/RH, collocation distance/height,
maintenance/outage flags, calibration state and model versions, and permission
to publish an independent audit.

## Starting facts for the public page

Re-check each one on the day of publishing.

| Fact | Source | Checked how |
|---|---|---|
| Nairobi recently installed two reference-grade monitors at Mama Lucy Hospital and the Nairobi/Tom Mboya Fire Station, plus roughly 87 low-cost sensors; sources differ on whether 87 includes the reference units | [Nairobi Air Quality Action Plan 2025-2029](https://kusudicausecomms.org/wp-content/uploads/2026/01/Nairobi-City-County-Air-Quality-Action-Plan-2025-2029.pdf), dated July 2025 | Read the PDF, not only excerpts |
| Kenya: 2 of 17 OpenAQ stations active in the week to 26 Dec 2026 | [Maiyo Research Institute](https://platform.maiyoinstitute.org/openaq/country/ke) | Third-party summary. Verify against OpenAQ |
| Uganda: 40 of 62 OpenAQ stations active | [Maiyo](https://platform.maiyoinstitute.org/openaq/country/ug) | Same caveat |
| Rwanda: government portal lists stations with data current to the fetch date, but download requires login/access approval | [REMA](https://aq.rema.gov.rw/displaydb/map_data) | Portal inspection |
| US embassy readings stopped being publicly shared in March 2025 | [UChicago / Devex](https://climate.uchicago.edu/news/why-did-the-us-state-department-stop-sharing-air-quality-data/) | Read article; do not imply measurement necessarily stopped |

"Active on OpenAQ" is not the same as "working". A station can run without
publishing there, and a station can publish while being wrong.

## The page

Route `/east-africa`, served like `/scene` in `backend/main.py`, from
`frontend/east-africa.html`. Read a committed JSON snapshot with its fetch
date, so the page never waits on a live API.

1. **Who is publishing air data here?** A map of East African monitors. Lit if
   it published in the last 30 days, dark if not. Label it "published to
   OpenAQ" and explain that this is incomplete coverage, not a census of every
   monitor.
2. **A real Uganda probe.** Show reference, version-1 and version-2 lines for a
   short time window from the public dataset. Label exactly what each series
   is. Until provenance is confirmed, say "version 1 (provenance being
   confirmed)" rather than "raw". Show completeness as well as error.
3. **Why independence matters.** Use the version-2 circularity caveat as the
   explanation: calibration can look excellent when the same reference period
   helped train it. AeroLoop's job is to separate raw, vendor-corrected and
   independently corrected evidence and test on data that was not used for
   tuning.
4. **What it would take for construction dust.** One cheap PM10 sensor beside
   one reference monitor through real high-concentration construction or dust
   episodes, long enough to cover humidity and drift, then a published verdict.
   End with a contact link for anyone who has either instrument or a suitable
   historical dataset.

Do not use an invented child or invented numeric exposure example. The real
Uganda comparison is stronger and avoids presenting imagination as evidence.

## Before publishing

- [ ] Version-1 provenance confirmed, or uncertainty stated exactly
- [ ] Coordinate and duplicate-series questions answered or disclosed
- [ ] PM2.5 and PM10 claims kept separate everywhere
- [ ] No modelled or imagined value presented as a measurement (`AGENTS.md`)
- [ ] CC BY 4.0 attribution for the Uganda dataset and licence/attribution for
  every other source
- [ ] Station list and last-reading dates pulled from OpenAQ itself
- [ ] "No completed East African audit yet" visible without scrolling far,
  unless that has become untrue
- [ ] Reads well on a phone on a slow connection
- [ ] Someone who lives there reads it

## Related

The [vision](vision.md) keeps UK construction dust as the first market. This
page adds a public story and a research lead; it does not change that order.
