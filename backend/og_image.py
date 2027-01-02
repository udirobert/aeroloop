"""Dynamic Open Graph share cards: the verdict is the preview.

When a verification appendix is shared, the card that renders in the feed
carries the falsifiable fact itself — the certificate's fact-headline, the
worst day, the week as a strip of paired dots. Same design rules as the
certificate (docs/design/review-2027-01.md, D5): fact first, method as a
receipt, indicative-not-certification framing, whole week including the best
day.
"""

import io
import os
import random
from typing import Any, Dict, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

_FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    name = "Gelasio-Bold.ttf" if bold else "Gelasio-Regular.ttf"
    return ImageFont.truetype(os.path.join(_FONT_DIR, name), size)


def cert_headline(score: Dict[str, Any]) -> Tuple[str, str]:
    """Port of the frontend certHeadline — keep the facts identical."""
    points = [p for p in score.get("daily_points") or []
              if p.get("subject") is not None and p.get("reference") is not None]
    n = len(points)
    status = score.get("status") or "unscored"
    if status == "insufficient_evidence":
        days = score.get("n_days")
        return (f"{days if days is not None else '?'} DAYS MEASURED. "
                "NOT ENOUGH FOR A VERDICT.", "the rule needs 7 qualifying days")
    if status == "fit":
        return (f"{n or '?'} DAYS. THE SENSOR TRACKED THE MONITOR.",
                "with caveats — fit is not truth")
    if status == "drifting":
        return (f"{n or '?'} DAYS. THE SENSOR IS DRIFTING.",
                "it passed the checks, but its error is moving")
    if n:
        low = sum(1 for p in points if p["subject"] < p["reference"])
        high = sum(1 for p in points if p["subject"] > p["reference"])
        if low == n:
            return (f"{n} DAYS. EVERY DAY READ LOW.",
                    "every single day, including the quiet ones")
        if high == n:
            return (f"{n} DAYS. EVERY DAY READ HIGH.",
                    "every single day, including the quiet ones")
        return (f"{n} DAYS. THE SENSOR AND THE MONITOR DISAGREE.",
                "it reads low more often than not" if low > high
                else "it reads high more often than not")
    return ("THIS SENSOR IS OUTSIDE THE INDICATIVE TARGETS.", "")


_STATUS_COLORS = {
    "fit": (78, 200, 184),
    "unfit": (231, 76, 60),
    "drifting": (226, 174, 89),
    "insufficient_evidence": (226, 174, 89),
}


def render_audit_card(payload: Dict[str, Any]) -> bytes:
    """1200x630 PNG share card for one verification appendix payload."""
    s = payload["score"]
    subj, audit = payload["subject"], payload["audit"]
    status = s.get("status") or "unscored"
    accent = _STATUS_COLORS.get(status, (160, 160, 160))

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (13, 18, 22))
    dr = ImageDraw.Draw(img)

    # the particle field as motif: haze left, gathering toward the reference
    # right — deterministic per-sensor so the card is stable for caching
    rng = random.Random(payload["payload_sha256"])
    for _ in range(150):
        x = rng.uniform(0, W)
        spread = 1 - (x / W) * 0.55
        y = rng.uniform(H * 0.5 - 190 * spread, H * 0.5 + 190 * spread)
        r = rng.uniform(1.0, 2.6)
        near = rng.random() < (x / W) ** 2
        col = accent if near else (70, 84, 88)
        alpha_col = tuple(int(c * (0.5 if near else 0.75)) for c in col)
        dr.ellipse([x - r, y - r, x + r, y + r], fill=alpha_col)

    # reference ring — the fixed point of truth
    dr.ellipse([W * 0.78 - 11, H * 0.5 - 11, W * 0.78 + 11, H * 0.5 + 11],
               outline=accent, width=3)

    head, sub = cert_headline(s)
    # headline fits by measurement, not guesswork: shrink until the widest
    # line clears the canvas with margin
    pad = 64
    max_w = W - pad * 2
    size = 76
    while size > 34:
        f_head = _font(True, size)
        if dr.textlength(head, font=f_head) <= max_w:
            break
        size -= 4
    else:
        f_head = _font(True, 34)
    f_sub = _font(False, 30)
    f_eye = _font(False, 22)
    f_num = _font(True, 92)
    f_small = _font(False, 24)

    y = 56
    dr.text((pad, y), "AEROLOOP AUDIT — INDICATIVE, NOT CERTIFICATION",
            font=f_eye, fill=(110, 128, 128))
    y += 66
    dr.text((pad, y), head, font=f_head, fill=(232, 238, 234))
    y += size + 18
    if sub:
        dr.text((pad, y), sub, font=f_sub, fill=(150, 164, 162))
        y += 48

    # the worst day — the single most shareable fact
    points = [p for p in s.get("daily_points") or []
              if p.get("subject") is not None and p.get("reference") is not None]
    if points:
        worst = max(points, key=lambda p: abs(p["subject"] - p["reference"]))
        day = str(worst["day"])
        wy = y + 26
        dr.text((pad, wy), f"worst day — {day}", font=f_small, fill=(130, 146, 144))
        ny = wy + 40
        dr.text((pad, ny), f"{worst['reference']:.1f}", font=f_num, fill=(78, 200, 184))
        dr.text((pad + 190, ny + 34), "monitor", font=f_small, fill=(110, 128, 128))
        dr.text((pad + 370, ny), f"{worst['subject']:.1f}", font=f_num, fill=accent)
        dr.text((pad + 560, ny + 34), "cheap sensor — µg/m³, daily mean",
                font=f_small, fill=(110, 128, 128))

        # the whole week as paired dots, best day included — pre-empts the
        # cherry-picking objection even in the share card
        base_y = H - 96
        n = len(points)
        maxv = max(max(p["subject"], p["reference"]) for p in points) or 1
        span = min(520, n * 44)
        for i, p in enumerate(points):
            cx = pad + (span * i / max(1, n - 1) if n > 1 else span / 2)
            scale = 46 / maxv
            ry = base_y - p["reference"] * scale
            sy = base_y - p["subject"] * scale
            dr.line([cx, ry, cx, sy], fill=(60, 70, 74), width=2)
            dr.ellipse([cx - 5, ry - 5, cx + 5, ry + 5], fill=(78, 200, 184))
            dr.ellipse([cx - 5, sy - 5, cx + 5, sy + 5], fill=accent)
        dr.text((pad + span + 26, base_y - 30),
                "the whole audited week —", font=f_small, fill=(110, 128, 128))
        dr.text((pad + span + 26, base_y - 4),
                "best day included", font=f_small, fill=(110, 128, 128))

    # verdict stamp + receipt line, bottom right
    label = {"fit": "FIT FOR PURPOSE — INDICATIVE", "unfit": "UNFIT — INDICATIVE",
             "drifting": "DRIFTING — INDICATIVE",
             "insufficient_evidence": "INSUFFICIENT EVIDENCE"}.get(status, status.upper())
    tw = dr.textlength(label, font=f_sub)
    dr.text((W - pad - tw, 56), label, font=f_sub, fill=accent)

    species = subj.get("species", "")
    window = f"{audit.get('window_start', '')} → {audit.get('window_end', '')}"
    receipt = f"{subj.get('uid', '')} · {species} · {window} · aeroloop.fly.dev"
    dr.text((pad, H - 44), receipt, font=f_eye, fill=(96, 110, 110))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_audit_card_or_none(payload: Optional[Dict[str, Any]]) -> Optional[bytes]:
    if not payload or not payload.get("score"):
        return None
    try:
        return render_audit_card(payload)
    except Exception:
        return None

def render_story_card(sensors) -> bytes:
    """1200x630 share card for /stories/the-swing: the migration chart IS the
    preview — every dot real, off-scale values arrowed, no clamping."""
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), (13, 18, 22))
    dr = ImageDraw.Draw(img)
    pad = 64

    f_eye = _font(False, 21)
    f_head = _font(True, 44)
    f_small = _font(False, 20)
    f_axis = _font(False, 16)

    dr.text((pad, 44), "AEROLOOP — A MEASURED FINDING · NETHERLANDS, 2–8 NOVEMBER 2026",
            font=f_eye, fill=(110, 128, 128))
    dr.text((pad, 84), "On Wednesday, all eleven read low.", font=f_head, fill=(232, 238, 234))
    dr.text((pad, 140), "By Saturday, nine had flipped.", font=f_head, fill=(232, 238, 234))

    # chart: x = day, y = signed deviation %, same semantics as the page
    days = sorted({d for s in sensors for d in s["daily"]})
    cx0, cx1 = pad + 46, W - pad - 20
    cy0, cy1 = 218, H - 96
    y_min, y_max = -60.0, 60.0

    def xpos(i):
        return cx0 + (cx1 - cx0) * (i + 0.5) / len(days)

    def ypos(v):
        v = max(y_min, min(y_max, v))
        return cy0 + (cy1 - cy0) * (1 - (v - y_min) / (y_max - y_min))

    # gridlines
    for v in (-60, -40, -20, 0, 20, 40, 60):
        y = ypos(v)
        strong = v == 0
        dr.line([cx0, y, cx1, y], fill=(52, 62, 66) if not strong else (150, 160, 158),
                width=2 if strong else 1)
        dr.text((cx0 - 40, y - 8), f"{v:+d}%", font=f_axis, fill=(100, 114, 114))
    # day labels
    for i, d in enumerate(days):
        lbl = d[8:] + " Nov"
        x = xpos(i)
        dr.text((x - dr.textlength(lbl, font=f_axis) / 2, cy1 + 14), lbl,
                font=f_axis, fill=(100, 114, 114))
    # dots
    arrow = (196, 110, 60)
    for i, d in enumerate(days):
        x = xpos(i)
        vals = [(s["uid"], s["daily"][d][0]) for s in sensors if d in s["daily"]]
        n = len(vals)
        for j, (uid, dev) in enumerate(vals):
            off = (j - (n - 1) / 2) * 5.2
            xo = x + off
            if abs(dev) > 60:
                y_edge = ypos(60 if dev > 0 else -60)
                if dev > 0:
                    dr.polygon([(xo, y_edge - 8), (xo - 4.5, y_edge), (xo + 4.5, y_edge)], fill=arrow)
                else:
                    dr.polygon([(xo, y_edge + 8), (xo - 4.5, y_edge), (xo + 4.5, y_edge)], fill=arrow)
            else:
                y = ypos(dev)
                dr.ellipse([xo - 3.4, y - 3.4, xo + 3.4, y + 3.4], fill=(210, 216, 210))
    # explainer in the empty midweek upper zone — clear of the weekend arrows
    ex = cx0 + (cx1 - cx0) * 0.18
    dr.text((ex, ypos(52)), "each dot: one sensor, one day, % vs",
            font=f_small, fill=(110, 128, 128))
    dr.text((ex, ypos(52) + 24), "the official monitor nearby",
            font=f_small, fill=(110, 128, 128))
    dr.text((ex, ypos(52) + 48), "— arrows carry off-scale truth",
            font=f_small, fill=arrow)

    dr.text((pad, H - 44), "eleven cheap sensors · PM10 daily means · nothing modelled"
            " · aeroloop.fly.dev/stories/the-swing",
            font=f_eye, fill=(96, 110, 110))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()

