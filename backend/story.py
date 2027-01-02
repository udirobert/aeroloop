"""The swing — the first AeroLoop story page.

One measured finding, server-rendered from the audit corpus: in the first
week of November 2026 every one of the eleven audited Dutch sensors read the
air cleaner than its reference monitor on Wednesday — and by Saturday nine
of the eleven were reading it dirtier. Nothing here is modelled: every dot
is one sensor on one day, computed from the stored audit rows.
"""

import json
import sqlite3

WINDOW_START = "2026-11-01"
SPECIES = "PM10"
DAYS = ["2026-11-02", "2026-11-03", "2026-11-04", "2026-11-05",
        "2026-11-06", "2026-11-07", "2026-11-08"]
DAY_LABELS = ["Mon 2", "Tue 3", "Wed 4", "Thu 5", "Fri 6", "Sat 7", "Sun 8"]


def load_swing(db_path: str):
    """Per-sensor daily signed deviations for the PM10 November window."""
    db = sqlite3.connect(db_path)
    rows = db.execute(
        "SELECT uid, reference, distance_m, score FROM sensor_audits "
        "WHERE species = ? AND window_start = ? ORDER BY uid",
        (SPECIES, WINDOW_START),
    ).fetchall()
    db.close()
    sensors = []
    for uid, reference, distance_m, score in rows:
        s = json.loads(score)
        daily = {}
        for d in s.get("daily_points", []):
            sub, ref = d.get("subject"), d.get("reference")
            if sub is not None and ref is not None and ref > 0:
                daily[d["day"]] = (sub - ref) / ref * 100.0, sub, ref
        if len(daily) < 4:
            continue
        sensors.append({
            "uid": uid,
            "reference": reference,
            "distance_m": distance_m,
            "status": s.get("status"),
            "daily": daily,
        })
    return sensors


def swing_stats(sensors):
    low_wed = sum(1 for s in sensors if s["daily"].get("2026-11-04", (0,))[0] < 0)
    tot_wed = sum(1 for s in sensors if "2026-11-04" in s["daily"])
    low_sat = sum(1 for s in sensors if s["daily"].get("2026-11-07", (0,))[0] < 0)
    tot_sat = sum(1 for s in sensors if "2026-11-07" in s["daily"])
    return low_wed, tot_wed, tot_sat - low_sat, tot_sat


def chart_svg(sensors):
    """Inline SVG: x = day, y = signed deviation %, one dot per sensor per day."""
    W, H = 880, 380
    pad_l, pad_r, pad_t, pad_b = 56, 18, 54, 44
    y_min, y_max = -60, 60
    iw = W - pad_l - pad_r
    ih = H - pad_t - pad_b

    def xpos(i):
        return pad_l + iw * (i + 0.5) / len(DAYS)

    def ypos(v):
        v = max(y_min, min(y_max, v))
        return pad_t + ih * (1 - (v - y_min) / (y_max - y_min))

    parts = [
        f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Deviation of each sensor from its reference monitor, per day, first week of November 2026" style="width:100%;height:auto;display:block">',
    ]
    # gridlines + labels every 20%
    for v in range(-60, 61, 20):
        y = ypos(v)
        strong = v == 0
        stroke = "#1c2320" if strong else "#c9c4b8"
        sw = 1.6 if strong else 0.7
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W - pad_r}" y2="{y:.1f}" '
            f'stroke="{stroke}" stroke-width="{sw}"/>'
        )
        parts.append(
            f'<text x="{pad_l - 8}" y="{y + 3.5:.1f}" text-anchor="end" '
            f'font-family="var(--al-mono)" font-size="10" fill="#7a7568">{v:+d}%</text>'
        )
    # zero-line endnote
    parts.append(
        f'<text x="{W - pad_r + 2}" y="{ypos(0) + 3:.1f}" font-family="var(--al-mono)" '
        f'font-size="9" fill="#7a7568"></text>'
    )
    # day columns
    for i, lab in enumerate(DAY_LABELS):
        x = xpos(i)
        parts.append(
            f'<text x="{x:.1f}" y="{H - pad_b + 18}" text-anchor="middle" '
            f'font-family="var(--al-mono)" font-size="10.5" fill="#55503f">{lab}</text>'
        )
        if i:
            parts.append(
                f'<line x1="{pad_l + iw * i / len(DAYS):.1f}" y1="{pad_t}" x2="{pad_l + iw * i / len(DAYS):.1f}" '
                f'y2="{H - pad_b}" stroke="#e5e0d4" stroke-width="0.6"/>'
            )
    # dots: teal above zero would invert the semantics — sign is what matters,
    # and the honest encoding is ink dots with the zero line doing the work
    rng = sorted(range(len(sensors)), key=lambda k: sensors[k]["uid"])
    for day_i, day in enumerate(DAYS):
        x = xpos(day_i)
        jittered = []
        for k in rng:
            s = sensors[k]
            if day not in s["daily"]:
                continue
            dev = s["daily"][day][0]
            jittered.append((k, dev))
        # vertical overlap control: tiny deterministic horizontal spread
        n = len(jittered)
        offscale_pos, offscale_neg = [], []
        for j, (k, dev) in enumerate(jittered):
            off = (j - (n - 1) / 2) * 4.6
            cx = x + off
            if abs(dev) > 60:
                # off-scale: an arrow at the boundary — never a silently clamped
                # dot. labels are stacked per column below, since jittered
                # positions are too close for side-by-side text.
                y_edge = ypos(60 if dev > 0 else -60)
                direction = -1 if dev > 0 else 1
                ay = y_edge + direction * 2
                parts.append(
                    f'<path d="M {cx:.1f} {ay + direction * 7:.1f} L {cx - 4:.1f} {ay:.1f} '
                    f'L {cx + 4:.1f} {ay:.1f} Z" fill="#8a3b12" opacity="0.9">'
                    f'<title>{sensors[k]["uid"]}: {dev:+.0f}% vs reference — off scale, arrowed</title></path>'
                )
                (offscale_pos if dev > 0 else offscale_neg).append(dev)
            else:
                y = ypos(dev)
                parts.append(
                    f'<circle cx="{cx:.1f}" cy="{y:.1f}" r="3.1" fill="#1c2320" opacity="0.78">'
                    f'<title>{sensors[k]["uid"]}: {dev:+.0f}% vs reference</title></circle>'
                )
        # value labels: a vertical stack at the column centre, largest magnitude
        # furthest out, so several off-scale readings in one day stay legible
        for sign, group in ((1, offscale_pos), (-1, offscale_neg)):
            group.sort(key=abs)
            for rank, dev in enumerate(group):
                if sign > 0:
                    ly = ypos(60) - 12 - rank * 10.5
                else:
                    # inside the plot, above the bottom triangles — the axis
                    # labels below must stay clear
                    ly = ypos(-60) - 14 - rank * 10.5
                parts.append(
                    f'<text x="{x:.1f}" y="{ly:.1f}" text-anchor="middle" '
                    f'font-family="var(--al-mono)" font-size="8.5" fill="#8a3b12">{dev:+.0f}</text>'
                )
    parts.append("</svg>")
    return "".join(parts)


def render_page(db_path: str) -> str:
    sensors = load_swing(db_path)
    low_wed, tot_wed, high_sat, tot_sat = swing_stats(sensors)
    svg = chart_svg(sensors)

    # method receipt rows — every fact checkable
    dists = sorted(s["distance_m"] for s in sensors if s["distance_m"])
    dist_min, dist_max = (round(dists[0]), round(dists[-1])) if dists else (0, 0)
    rows = "".join(
        f'<tr><td><a href="/appendix/{s["uid"]}?species=PM10">{s["uid"]}</a></td>'
        f'<td>{s["reference"]}</td><td>{round(s["distance_m"] or 0)} m</td>'
        f'<td class="num">{s["daily"].get("2026-11-04", (0,))[0]:+.0f}%</td>'
        f'<td class="num">{s["daily"].get("2026-11-07", (0,))[0]:+.0f}%</td></tr>'
        for s in sensors
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta property="og:title" content="On Wednesday all eleven read low. By Saturday, nine had flipped. — AeroLoop">
<meta property="og:description" content="Eleven cheap air sensors in the Netherlands, checked against the official monitors near them. One measured week, every dot real.">
<meta property="og:type" content="article">
<meta property="og:image" content="https://aeroloop.fly.dev/stories/the-swing/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">
<title>On Wednesday all eleven read low. By Saturday, nine had flipped. — AeroLoop</title>
<meta name="description" content="Eleven cheap air sensors in the Netherlands, checked against the official monitors near them. One measured week, every dot real.">
<link rel="preload" href="/static/fonts/fraunces-var.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/static/fonts/inter-var.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/static/aeroloop-system.css">
<style>
  *{{box-sizing:border-box}}
  main{{position:relative;max-width:900px;margin:0 auto;padding:0 24px 72px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}}
  .hero{{padding:clamp(40px,6vw,64px) 0 10px}}
  .kicker{{font-family:var(--al-mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--al-teal);margin-bottom:16px}}
  h1{{font-family:var(--al-serif);font-size:clamp(30px,4.4vw,50px);line-height:1.06;letter-spacing:-.02em;font-weight:460;margin:0 0 18px;max-width:21ch}}
  .lede{{color:var(--al-muted);max-width:60ch;font-size:clamp(15px,1.8vw,17.5px);line-height:1.6;margin:0}}
  .lede strong{{color:var(--al-ink)}}
  .chart-wrap{{margin:34px 0 8px;border-top:2px solid var(--al-ink);border-bottom:1px solid var(--al-line);padding:22px 0 14px}}
  .chart-cap{{font-size:12px;color:var(--al-faint);line-height:1.55;max-width:64ch;margin-top:8px}}
  .prose{{max-width:66ch;font-size:15.5px;line-height:1.65;color:var(--al-ink)}}
  .prose h2{{font-family:var(--al-serif);font-size:clamp(20px,2.6vw,26px);font-weight:560;letter-spacing:-.01em;margin:40px 0 12px}}
  .prose p{{margin:0 0 14px}}
  .receipt{{margin:34px 0;border:1px solid var(--al-line);border-radius:12px;padding:18px 20px;background:color-mix(in srgb,var(--al-paper) 70%,transparent)}}
  .receipt h3{{font-family:var(--al-mono);font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--al-faint);margin:0 0 12px;font-weight:600}}
  .kv{{display:grid;grid-template-columns:max-content 1fr;gap:5px 18px;font-size:13px;line-height:1.5}}
  .kv dt{{color:var(--al-faint);font-family:var(--al-mono);font-size:11px;padding-top:2px}}
  .kv dd{{margin:0}}
  table{{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:14px}}
  th{{font-family:var(--al-mono);font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:var(--al-faint);text-align:left;padding:6px 8px;border-bottom:1.5px solid var(--al-line);font-weight:600}}
  td{{padding:5px 8px;border-bottom:1px solid color-mix(in srgb,var(--al-line) 55%,transparent)}}
  td.num{{font-variant-numeric:tabular-nums;text-align:right}}
  td a{{color:var(--al-teal);text-decoration:none;font-weight:600}}
  .eclass{{display:inline-block;font-family:var(--al-mono);font-size:9.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--al-warn-accent);border:1.5px solid var(--al-warn-accent);border-radius:6px;padding:3px 8px;margin-top:4px}}
  footer{{color:var(--al-faint);font-size:11.5px;margin-top:36px;line-height:1.6}}
  nav.back{{margin-top:26px;font-size:13px}}
  nav.back a{{color:var(--al-teal);text-decoration:none;font-weight:600}}
</style>
</head>
<body>
<main id="main">
  <div class="hero">
    <div class="kicker">AeroLoop · a measured finding · retrospective audit</div>
    <h1>On Wednesday, all eleven read the air cleaner than it was. By Saturday, nine had flipped.</h1>
    <p class="lede">In the first week of November 2026 we compared <strong>eleven cheap air sensors</strong> in the
    Netherlands with the <strong>official reference monitors</strong> near them — between 7 and 434 metres
    away — hour by hour. On Wednesday 4 November, every one of the eleven read less PM10 dust than the
    monitor said was there. By Saturday the 7th, nine of the eleven were reading <em>more</em>. In the means: the references rose
    from 11&nbsp;µg/m³ on Wednesday to 39 on Saturday; the sensors rose from 8 to 55.</p>
  </div>

  <div class="chart-wrap">
    {svg}
    <div class="chart-cap">Each dot is one sensor on one day: how far its daily mean sat above or below its
    reference monitor's, in percent. Eleven sensors, seven days, no modelling. The axis ends at ±60%;
    eight readings exceed it and are drawn as brown arrows carrying their true values — nothing is
    silently clipped. The cluster sinks below the zero line midweek and rises above it at the weekend —
    the migration is the finding.</div>
  </div>

  <div class="prose">
    <h2>What this is consistent with</h2>
    <p>There are at least two candidate explanations, and we have tested neither. Most low-cost dust sensors
    count particles optically, and optical particle counters are known in the literature to respond to
    humidity: water condenses on particles and they scatter light like larger particles. But the simpler
    reading is in the numbers above: the sensors under-read when the air was clean and over-read when it was
    dirty — a wrong calibration curve would produce exactly this sign flip with no weather involved at all.
    What we can stand behind is what was measured, which is the chart above.</p>

    <h2>What this is not</h2>
    <p>This is not proof that cheap sensors are useless, and it is not a verdict on any one device. These are
    volunteers' sensors; some sit hundreds of metres from the reference they were checked against, and part
    of any difference may be location rather than the instrument. The audit is retrospective — it was run
    after the window closed, with no correction tuned and no held-out split. One week, one network, one
    country. That is all this page claims.</p>

    <h2>Why it matters anyway</h2>
    <p>Numbers from sensors like these feed public air-quality apps and maps, and the apps do not say when
    a measurement disagrees with the official network nearby. An independent check that does — openly,
    with the losses included — is the point of AeroLoop. This page is a retrospective audit of one week;
    continuous auditing as new windows close is what we are building, and every verdict we publish carries
    the evidence behind it.</p>
  </div>

  <div class="receipt">
    <h3>The receipt — everything above is checkable</h3>
    <dl class="kv">
      <dt>evidence class</dt><dd><span class="eclass">Retrospective audit</span> — run after the window closed; no correction tuned, no held-out split</dd>
      <dt>subjects</dt><dd>11 sensor.community sensors, Netherlands — 9× SDS011, 2× SPS30 optical particle counters</dd>
      <dt>reference</dt><dd>RIVM Luchtmeetnet official monitors, {dist_min}–{dist_max} m away — public near-real-time series; RIVM validates its data retrospectively, and we have not confirmed this week's validation status</dd>
      <dt>measurement</dt><dd>PM10 daily means, 2–8 November 2026, paired hours only</dd>
      <dt>the swing</dt><dd>{low_wed}/{tot_wed} read low on Wed 4 Nov; {high_sat}/{tot_sat} read high on Sat 7 Nov</dd>
    </dl>
    <table>
      <thead><tr><th>sensor</th><th>reference</th><th>distance</th><th style="text-align:right">Wed 4 Nov</th><th style="text-align:right">Sat 7 Nov</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>

  <nav class="back"><a href="/">← the audit console</a> · <a href="/feed">every verdict, citable</a> · <a href="/claims">the claims register</a></nav>

  <div class="receipt">
    <h3>Reproduce or correct this page</h3>
    <dl class="kv">
      <dt>the data</dt><dd><a href="/stories/the-swing/data.json" style="color:var(--al-teal)">all 77 sensor-day pairs as JSON</a> — sensor and reference daily means, paired hours only</dd>
      <dt>the formula</dt><dd>deviation % = (sensor daily mean − reference daily mean) ÷ reference daily mean × 100, per sensor per day, no smoothing</dd>
      <dt>corrections</dt><dd>wrong about something? open an issue at <a href="https://github.com/udirobert/aeroloop/issues" style="color:var(--al-teal)">github.com/udirobert/aeroloop</a> — material corrections are published here with a date</dd>
      <dt>change log</dt><dd>2 January 2027 — first publication</dd>
    </dl>
  </div>

  <footer>Every dot on this page is computed from the stored audit rows; nothing is modelled or synthetic.
  AeroLoop is the independent auditor for air-quality data — proof you can check.</footer>
</main>
</body>
</html>"""

def swing_data_json(db_path: str) -> dict:
    """Every number behind the story page, as portable data — the reproduction
    download. paired hours only, no smoothing, formula in the page footer."""
    sensors = load_swing(db_path)
    rows = []
    for s in sensors:
        for day in sorted(s["daily"]):
            dev, sensor_mean, ref_mean = s["daily"][day]
            rows.append({
                "uid": s["uid"],
                "reference": s["reference"],
                "distance_m": round(s["distance_m"] or 0, 1),
                "day": day,
                "sensor_mean": round(sensor_mean, 2),
                "reference_mean": round(ref_mean, 2),
                "deviation_pct": round(dev, 2),
            })
    return {
        "story": "the-swing",
        "window": "2026-11-02 to 2026-11-08",
        "species": "PM10",
        "unit": "µg/m³ daily means, paired hours only",
        "formula": "deviation_pct = (sensor_mean - reference_mean) / reference_mean * 100",
        "evidence_class": "retrospective audit — no correction tuned, no held-out split",
        "rows": rows,
    }

