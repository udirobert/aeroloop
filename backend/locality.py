"""Locality lookup: what does AeroLoop know near a given point?

Answers the question a visitor actually asks — "is there verified air-quality
evidence near me?" — with an honest three-state verdict: verified (audited
sensors nearby), ingredients (reference monitors and/or low-cost sensors exist
but nothing is verified yet), or none. Never overstates coverage.
"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

import db

# distances in km
VERIFIED_KM = 25.0
INGREDIENTS_KM = 40.0
NEAREST_N = 5

_geocode_cache: Dict[str, Dict[str, Any]] = {}
_geocode_last = 0.0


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
        d = _haversine_km(lat, lon, s["lat"], s["lon"])
        status = (a.get("score") or {})
        if isinstance(status, str):
            try:
                status = json.loads(status)
            except Exception:
                status = {}
        audit_rows.append({"uid": a["uid"], "species": a["species"],
                           "reference": a["reference"],
                           "sensor_lat": s["lat"], "sensor_lon": s["lon"],
                           "distance_km": round(d, 1),
                           "audited_at": a.get("audited_at")})
    audit_rows.sort(key=lambda x: x["distance_km"])

    nearest_ref = ref_rows[0]["distance_km"] if ref_rows else None
    nearest_sensor = sensor_rows[0]["distance_km"] if sensor_rows else None

    verified_near = [a for a in audit_rows if a["distance_km"] <= VERIFIED_KM]
    ingredients = (
        (nearest_ref is not None and nearest_ref <= INGREDIENTS_KM)
        or (nearest_sensor is not None and nearest_sensor <= INGREDIENTS_KM)
    )
    if verified_near:
        status = "verified"
        uids = sorted({a["uid"] for a in verified_near})
        summary = (f"{len(uids)} sensor{'s' if len(uids) != 1 else ''} within "
                   f"{VERIFIED_KM:.0f} km holdout-verified against reference monitors.")
    elif ingredients:
        status = "ingredients"
        parts = []
        if nearest_ref is not None and nearest_ref <= INGREDIENTS_KM:
            parts.append("a qualifying reference monitor")
        if nearest_sensor is not None and nearest_sensor <= INGREDIENTS_KM:
            parts.append("low-cost sensors")
        summary = ("The ingredients exist near you — " + " and ".join(parts) +
                   " — but nothing here is verified yet.")
    else:
        status = "none"
        summary = "No verified coverage or monitoring ingredients near this location yet."

    return {
        "query": {"lat": lat, "lon": lon, "place": place},
        "coverage": {"status": status, "summary": summary,
                     "verified_radius_km": VERIFIED_KM},
        "audits_nearby": audit_rows[:NEAREST_N],
        "references_nearby": ref_rows[:NEAREST_N],
        "sensors_nearby": sensor_rows[:NEAREST_N],
        "counts": {"references_total": len(refs), "sensors_total": len(sensor_rows),
                   "audited_pairs_total": len(audit_rows)},
    }
