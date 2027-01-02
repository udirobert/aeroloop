"""Locality lookup: what does AeroLoop know near a given point?

Answers the question a visitor actually asks — "can I trust the air number
near me?" — with an honest three-state verdict: audited (sensors checked
against reference monitors nearby, each with its fit/unfit verdict),
ingredients (monitors and/or low-cost sensors exist but nothing is audited
yet), or none. Never overstates coverage, never hides an unfit verdict
behind the word "verified", and never lists distant instruments as if they
were local answers.
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

import db
import trust

# distances in km
AUDITED_KM = 25.0
INGREDIENTS_KM = 40.0
NEAREST_N = 5

_geocode_cache: Dict[str, Dict[str, Any]] = {}
_geocode_last = 0.0

# sensor verdicts get the retrospective evidence class: the audit is scored
# after the measurement window closed, with no train/holdout split and no
# pre-truth commitment. Never upgrade this label without the mechanism to
# back it (see docs/design/review-2027-01.md, decision D1).
EVIDENCE_CLASS = "retrospective"

# evidence that is not a sensor audit, indexed by rough bounding box:
# (lat_min, lat_max, lon_min, lon_max, label, url, evidence_class)
REGIONAL_EVIDENCE = [
    (-1.5, 1.5, 29.5, 35.5,
     "The East Africa pilot: correction helps low-cost sensors here — independence is the hard part. "
     "Forward-split evidence and the Uganda probe, including what it does not prove.",
     "/east-africa", "forward-split"),
]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def geocode_place(place: str) -> Optional[Dict[str, Any]]:
    """Geocode via OpenStreetMap Nominatim, politely (1 req/s, cached).

    Returns None offline or when nothing matches — callers fall back to
    asking for coordinates instead."""
    key = place.strip().lower()
    if not key:
        return None
    if key in _geocode_cache:
        return _geocode_cache[key]
    global _geocode_last
    wait = 1.1 - (time.time() - _geocode_last)
    if wait > 0:
        time.sleep(wait)
    q = urllib.parse.urlencode({"q": place, "format": "json", "limit": 1})
    req = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{q}",
        headers={"User-Agent": "aeroloop-locality-lookup/1.0 (https://aeroloop.fly.dev)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            hits = json.loads(resp.read())
        _geocode_last = time.time()
    except Exception:
        _geocode_last = time.time()
        return None
    if not hits:
        _geocode_cache[key] = None
        return None
    hit = {"lat": float(hits[0]["lat"]), "lon": float(hits[0]["lon"]),
           "display": hits[0].get("display_name", place)}
    _geocode_cache[key] = hit
    return hit


def _worst_day(daily_points: list) -> Optional[Dict[str, Any]]:
    """The day with the largest absolute sensor-reference divergence."""
    best = None
    for d in daily_points or []:
        if d.get("subject") is None or d.get("reference") is None:
            continue
        err = abs(float(d["subject"]) - float(d["reference"]))
        if best is None or err > best["abs_error"]:
            best = {"day": str(d["day"]),
                    "sensor": round(float(d["subject"]), 1),
                    "reference": round(float(d["reference"]), 1),
                    "abs_error": round(err, 1)}
    return best


def _audit_row(a: Dict[str, Any], sensor: Dict[str, Any],
               lat: float, lon: float,
               ref: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    score = trust.rescore_stored_score(a.get("score") or {}, a["species"])
    daily_stats = score.get("daily") or {}
    daily_points = score.get("daily_points") or []
    # daily_points survive rescore only when present in the stored payload;
    # rescore recomputes stats from them but does not pass them through.
    if not daily_points:
        daily_points = (a.get("score") or {}).get("daily_points") or []
    status = score.get("status") or "unknown"
    mean_sensor = None
    mean_ref = daily_stats.get("mean_reference")
    if mean_ref is not None and daily_stats.get("bias") is not None:
        mean_sensor = round(mean_ref + daily_stats["bias"], 2)
    ref = ref or {}
    ref_distance_user = None
    if ref.get("lat") is not None:
        ref_distance_user = round(_haversine_km(lat, lon, ref["lat"], ref["lon"]), 1)
    return {
        "uid": a["uid"], "species": a["species"],
        "reference": a["reference"],
        "reference_name": ref.get("name"),
        "reference_network": ref.get("network"),
        "reference_distance_user_km": ref_distance_user,
        "sensor_reference_distance_m": a.get("distance_m"),
        "sensor_lat": sensor["lat"], "sensor_lon": sensor["lon"],
        "distance_km": round(_haversine_km(lat, lon, sensor["lat"], sensor["lon"]), 1),
        "audited_at": a.get("audited_at"),
        "window_start": a.get("window_start"),
        "window_end": a.get("window_end"),
        "verdict": status,
        "evidence_class": EVIDENCE_CLASS,
        "n_days": score.get("n_days"),
        "mean_reference": mean_ref,
        "mean_sensor": mean_sensor,
        "bias": daily_stats.get("bias"),
        "r2": daily_stats.get("r2"),
        "drift_flag": bool((score.get("drift") or {}).get("drift_flag")),
        "worst_day": _worst_day(daily_points),
        "daily_points": [
            {"day": str(d["day"]),
             "subject": d.get("subject"),
             "reference": d.get("reference")}
            for d in daily_points
            if d.get("subject") is not None and d.get("reference") is not None
        ],
    }


def locality_report(lat: float, lon: float, place: Optional[str] = None) -> Dict[str, Any]:
    sensors = {s["uid"]: s for s in db.get_sensors()}
    refs: Dict[str, Dict[str, Any]] = {}
    for r in db.get_reference_sites():
        if r["qualifies"] and r.get("lat") is not None:
            refs.setdefault(r["code"], r)

    ref_rows = []
    for r in refs.values():
        d = _haversine_km(lat, lon, r["lat"], r["lon"])
        ref_rows.append({"code": r["code"], "name": r.get("name"), "network": r["network"],
                         "lat": r["lat"], "lon": r["lon"], "distance_km": round(d, 1)})
    ref_rows.sort(key=lambda x: x["distance_km"])

    sensor_rows = []
    for s in sensors.values():
        if s.get("lat") is None:
            continue
        d = _haversine_km(lat, lon, s["lat"], s["lon"])
        sensor_rows.append({"uid": s["uid"], "lat": s["lat"], "lon": s["lon"],
                            "indoor": bool(s["indoor"]), "distance_km": round(d, 1)})
    sensor_rows.sort(key=lambda x: x["distance_km"])

    audit_rows = []
    seen = set()
    for a in db.get_sensor_audits():
        s = sensors.get(a["uid"]) or {}
        if s.get("lat") is None:
            continue
        key = (a["uid"], a["species"])
        if key in seen:
            continue
        seen.add(key)
        audit_rows.append(_audit_row(a, s, lat, lon, ref=refs.get(a["reference"])))
    audit_rows.sort(key=lambda x: x["distance_km"])

    nearest_ref = ref_rows[0]["distance_km"] if ref_rows else None
    nearest_sensor = sensor_rows[0]["distance_km"] if sensor_rows else None
    nearest_audit_anywhere = audit_rows[0]["distance_km"] if audit_rows else None

    audited_near = [a for a in audit_rows if a["distance_km"] <= AUDITED_KM]
    ingredients = (
        (nearest_ref is not None and nearest_ref <= INGREDIENTS_KM)
        or (nearest_sensor is not None and nearest_sensor <= INGREDIENTS_KM)
    )

    def verdict_counts(rows):
        counts: Dict[str, int] = {}
        for a in rows:
            counts[a["verdict"]] = counts.get(a["verdict"], 0) + 1
        return counts

    if audited_near:
        status = "audited"
        uids = sorted({a["uid"] for a in audited_near})
        counts = verdict_counts(audited_near)
        parts = []
        for verdict in ("fit", "drifting", "unfit", "insufficient_evidence"):
            if verdict in counts:
                n = counts[verdict]
                label = {"fit": "fit", "drifting": "drifting",
                         "unfit": "unfit", "insufficient_evidence": "insufficient evidence"}[verdict]
                parts.append(f"{n} {label}")
        summary = (f"{len(uids)} audited sensor{'s' if len(uids) != 1 else ''} within "
                   f"{AUDITED_KM:.0f} km — verdicts: " + ", ".join(parts) +
                   ". Audited means checked against a reference monitor; it does not mean fit.")
    elif ingredients:
        status = "ingredients"
        parts = []
        if nearest_ref is not None and nearest_ref <= INGREDIENTS_KM:
            parts.append("a qualifying reference monitor")
        if nearest_sensor is not None and nearest_sensor <= INGREDIENTS_KM:
            parts.append("low-cost sensors")
        summary = ("The ingredients exist near you — " + " and ".join(parts) +
                   " — but no sensor here has been audited yet. Until one is, "
                   "the sensors around you are claims, not evidence.")
    else:
        status = "none"
        summary = "No audited coverage or monitoring ingredients near this location yet."

    # never list instruments beyond the ingredients radius as if they were
    # local — a sensor 250 km away is not an answer about this air
    audits_listed = [a for a in audit_rows if a["distance_km"] <= INGREDIENTS_KM][:NEAREST_N]
    refs_listed = [r for r in ref_rows if r["distance_km"] <= INGREDIENTS_KM][:NEAREST_N]
    sensors_listed = [s for s in sensor_rows if s["distance_km"] <= INGREDIENTS_KM][:NEAREST_N]

    regional = [{"label": lbl, "url": url, "evidence_class": ec}
                for la0, la1, lo0, lo1, lbl, url, ec in REGIONAL_EVIDENCE
                if la0 <= lat <= la1 and lo0 <= lon <= lo1]

    return {
        "query": {"lat": lat, "lon": lon, "place": place},
        "regional_evidence": regional,
        "coverage": {"status": status, "summary": summary,
                     "audited_radius_km": AUDITED_KM,
                     "nearest_audited_sensor_km": (round(nearest_audit_anywhere, 1)
                                                   if nearest_audit_anywhere is not None else None)},
        "audits_nearby": audits_listed,
        "references_nearby": refs_listed,
        "sensors_nearby": sensors_listed,
        "counts": {"references_total": len(refs), "sensors_total": len(sensor_rows),
                   "audited_pairs_total": len(audit_rows)},
    }
