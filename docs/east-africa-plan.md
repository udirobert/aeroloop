# East Africa page: plan

Written 29 December 2026. Status: planned, nothing built.

## Goal

One public link, in English, that lets someone in East Africa see and feel
why checking air sensors matters. It should need no explanation in the
message that carries it.

## The line we can honestly say today

> Cheap sensors are how much of East Africa measures its air. Someone has to
> check they are telling the truth.

AeroLoop has **not** audited an East African sensor. The page must say so.
Its audits so far come from London and the Netherlands.

## Starting facts

Re-check each one on the day of publishing.

| Fact | Source | Checked how |
|---|---|---|
| Nairobi had 2 reference-grade monitors (Mama Lucy Hospital, Nairobi Fire Station) and 87 low-cost sensors | [Nairobi Air Quality Action Plan 2025-2029](https://kusudicausecomms.org/wp-content/uploads/2026/01/Nairobi-City-County-Air-Quality-Action-Plan-2025-2029.pdf), dated July 2025 | Search excerpt |
| Kenya: 2 of 17 OpenAQ stations active in the week to 26 Dec 2026 | [Maiyo Research Institute](https://platform.maiyoinstitute.org/openaq/country/ke) | Third-party summary. Verify against OpenAQ |
| Uganda: 40 of 62 OpenAQ stations active | [Maiyo](https://platform.maiyoinstitute.org/openaq/country/ug) | Same caveat |
| Rwanda: government portal lists many stations with data to 29 Dec 2026 | [REMA](https://aq.rema.gov.rw/displaydb/map_data) | Search excerpt |
| US embassy readings stopped being published in March 2025 | [UChicago / Devex](https://climate.uchicago.edu/news/why-did-the-us-state-department-stop-sharing-air-quality-data/) | Search excerpt |
| Mukuru children: current wheeze 9.5% vs 6.4% in Buruburu (Meme et al. 2023) | Cited in the Nairobi action plan | Read the original before quoting. A difference between areas, not proof of one cause |

"Active on OpenAQ" is not the same as "working". A station can run without
publishing there (Rwanda shows this).

## Data for a first East African audit

I have not found a ready, independent sensor and reference pair. Candidates:

| Source | What it offers | Catch |
|---|---|---|
| [University of Nairobi collocation study](https://doi.org/10.5194/egusphere-egu25-20267) | BAM-1022 beside AirQo and two other sensors, Feb to Dec 2024 | Only the abstract is in hand. Ask the authors for data. **Best lead** |
| [AirQo API](https://platform.airqo.net/docs/api/intro/) | Sensors and some reference monitors across Africa | Needs a token. Free tier gives 7 days of calibrated data |
| [Mendeley r3hgnrb73w](https://data.mendeley.com/datasets/r3hgnrb73w/2) | Uganda 2019-2020, sensors and one BAM-1022, CC BY 4.0 | Sensor values are already calibrated. Download needs a browser |
| [sensors.AFRICA API](https://sensors.africa/air/data) | Low-cost readings, including Nairobi | No reference monitor |
| [REMA](https://aq.rema.gov.rw/displaydb/map_data) | Rwanda reference stations; one is named `GITEGA_COLOCATION` | Access terms and paired sensor unknown |

**Independence rule:** if a sensor's values were calibrated against the same
reference monitor we score them with, that is not an independent audit. Ask
for raw values, or do not give a verdict.

AirQo already calibrates its own network. Approach them as a partner who
might want an outside check, not as a vendor to catch out.

## The page

Route `/east-africa`, served like `/scene` in `backend/main.py`, from
`frontend/east-africa.html`. Read a committed JSON snapshot with its fetch
date, so the page never waits on a live API.

1. **Who is watching the air here?** A map of East African monitors. Lit if it
   published in the last 30 days, dark if not. Scrolling takes it from "ever
   reported" to "reporting now". Label it "published to OpenAQ".
2. **One person.** "Imagine a nine-year-old walking to school past a building
   site." Label it as imagined. Show the reading a sensor gives beside what a
   reference monitor would give, marked as an illustration with no real site
   named. PM10 is the pollutant for construction dust.
3. **This really happens.** One real failed audit from our corpus, with its
   actual location (Europe), numbers and date. Pull them from production.
4. **What it would take.** One cheap sensor beside one reference monitor for
   at least four to six weeks
   ([AirQo guidance](https://platform.airqo.net/docs/data-access/researchers-guide/field-deployment-and-calibration-guidance/)),
   then a published verdict. End with a contact link for anyone who has either.

## Before publishing

- [ ] Station list and last-reading dates pulled from OpenAQ itself
- [ ] No modelled or imagined value presented as a measurement (`AGENTS.md`)
- [ ] "Not yet audited in East Africa" visible without scrolling far
- [ ] Reads well on a phone on a slow connection
- [ ] Attribution and licence line for every data source
- [ ] Someone who lives there reads it

## Related

The [vision](vision.md) keeps UK construction dust as the first market. This
page adds a public story and a research lead; it does not change that order.
