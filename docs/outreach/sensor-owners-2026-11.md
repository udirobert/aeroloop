# Sensor-owner outreach — private round before publication

Status: **draft — needs the user's reply address and send decision**
Reviewed against Claude's pre-publication checklist (hostile review, 2026-01-02).

## Why private first

Eleven people in the Netherlands host the sensors this audit scored. Their
devices are named by uid on a public page. Before the story goes to
citizen-sensing groups or anyone else, each owner gets:

1. their own numbers, both pollutants, with the siting caveat
2. notice that their sensor appears in the audit (and sc:89661 that it is
   *featured* on the homepage)
3. a reply route that is not a GitHub account
4. a reply-by date, after which the story goes out with whatever corrections
   arrived incorporated

## Language rules (from the hostile review — do not negotiate)

- Never say "weekend doubling": Sunday 8 Nov was 83% high at the featured
  pair, Saturday 7 Nov only 35% high. Say what each day did.
- Never say siting is ruled out. "Sited 7 m apart" is the whole sentence.
  Even at 7 m, location explains part of any difference.
- Never say "your sensor is broken/lying/unfit" in isolation — the verdict
  word always rides with its signed figure and the audit class
  (indicative, retrospective, not a certification).
- "Tracked" verdicts can still read far low in percentage terms (the EPA
  target band is absolute-error-based; at low concentrations large
  percentage deviations pass). Say so plainly — sc:89661 is the example.

## The numbers each owner gets

Reference: RIVM Luchtmeetnet stations, week of 2–8 Nov 2026 (daily means,
µg/m³). Audits are indicative vs US EPA 24-hour performance targets —
not MCERTS, not a certification. Distances are sensor-to-reference.

### PM10 (the swing week — the story)

| sensor | distance | type | verdict | median dev vs reference |
|---|---|---|---|---|
| sc:89661 | 7 m | SDS011 | not tracking | −6.7% |
| sc:83819 | 65 m | SDS011 | tracked | −29.4% |
| sc:58553 | 194 m | SDS011 | not tracking | −21.8% |
| sc:93588 | 206 m | SDS011 | not tracking | +0.9% |
| sc:83736 | 219 m | SDS011 | not tracking | −10.1% |
| sc:13607 | 267 m | SDS011 | not tracking | −15.5% |
| sc:93833 | 315 m | SDS011 | not tracking | −2.0% |
| sc:83702 | 317 m | SDS011 | not tracking | +3.1% |
| sc:95790 | 361 m | SPS30 | not tracking | −12.4% |
| sc:91608 | 391 m | SPS30 | tracked | −22.1% |
| sc:99313 | 434 m | SDS011 | not tracking | −22.2% |

### PM2.5 (same week — percentages are large because concentrations are low)

| sensor | distance | type | verdict | median dev vs reference |
|---|---|---|---|---|
| sc:89661 | 7 m | SDS011 | tracked | −52.6% |
| sc:83819 | 65 m | SDS011 | not tracking | −77.1% |
| sc:58553 | 194 m | SDS011 | tracked | −37.9% |
| sc:93588 | 206 m | SDS011 | not tracking | +21.3% |
| sc:83736 | 219 m | SDS011 | tracked | −68.1% |
| sc:13607 | 267 m | SDS011 | insufficient evidence | −1.3% |
| sc:93833 | 315 m | SDS011 | tracked | −46.3% |
| sc:83702 | 317 m | SDS011 | not tracking | −61.2% |
| sc:95790 | 361 m | SPS30 | insufficient evidence | +23.9% |
| sc:91608 | 391 m | SPS30 | tracked | −19.3% |
| sc:99313 | 434 m | SDS011 | not tracking | −41.6% |

## Message template (per owner)

> Subject: Your sensor sc:XXXXX in an independent audit — your numbers first, before we publish
>
> Hello —
>
> I'm building AeroLoop, an independent auditor for air-quality data. We
> compared public sensor.community readings against the nearest RIVM
> reference monitor for the week of 2–8 November 2026, and your sensor
> sc:XXXXX is one of the eleven close enough to a reference station to score.
>
> Before we publish anything, you get your numbers privately:
>
> - PM10: [verdict] — median deviation [X]% vs the reference, [N] m away
> - PM2.5: [verdict] — median deviation [Y]%
> - Your certificate, with every daily pair we used: [versioned link]
>
> What this means and doesn't: the comparison is indicative — your sensor and
> the reference don't measure the same air, and part of any difference is
> location, height, and siting, not the device. The verdicts compare against
> US EPA 24-hour performance targets; they are not a certification and not a
> verdict on you. The reference data itself is near-real-time series that
> RIVM validates retrospectively.
>
> [For sc:89661 only:] Your sensor is the closest-sited in the group (7 m
> from the reference), so it is the featured pair on the homepage chart. We
> would much rather have your blessing or your corrections first.
>
> If anything looks wrong — the siting, the pairing, the numbers — reply to
> this email (or open an issue on the GitHub repo if you prefer) by
> **[reply-by date — suggest 7 days from send]**. After that date the story
> goes out with whatever we've heard incorporated, and corrections remain
> open permanently — every certificate carries a versioned link, so a
> correction never silently rewrites history.
>
> The data and method are public: aeroloop.fly.dev/stories/the-swing
>
> [name] — [reply address]

## Channels (in order of realism)

1. **sensor.community** — owners register devices with an account; there is
   no public per-sensor contact. The realistic path is the project itself:
   the forum (forum.sensor.community) and the contact at sensor.community
   — ask them to forward the per-owner notes, or post in the Netherlands
   subforum where owners of these uids may recognize their devices.
2. **RIVM / Luchtmeetnet contact** — they know the citizen-science
   landscape and the Samen Meten community these sensors belong to.
3. **Samen Meten aan Luchtkwaliteit** — the Dutch citizen-sensing programme
   (samenmeten.nl) — both a channel to owners and the first group for the
   public round afterwards.
4. Waag Society, Luftdaten.info alumni channels, the sensor.community
   Discord/Matrix.

## Sequence

1. User fills in reply address + name, picks reply-by date (7 days)
2. Send the sensor.community forward-request + Samen Meten note
3. Wait the window; incorporate corrections (change log on the story page)
4. Then the public round: citizen-sensing groups, then journalists if any bite
5. Mother test (docs/design/mother-test.md) can run in parallel — it does
   not depend on outreach
