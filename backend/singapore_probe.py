"""Singapore feasibility probe for a TLC-oriented tropical audit (evidence only).

Question: can NEA open data + public low-cost sensors in Singapore support a
co-location audit in AeroLoop's existing sense (outdoor sensor within 500 m of
a qualifying reference site, scored on paired hours)?

Honesty rules carried over from the Uganda probe (docs/east-africa-plan.md):
- NEA publishes REGION-level readings (5 regions). The lat/lon in the API are
  `labelLocation` map-label points, NOT monitoring-station coordinates, so
  distances to them are NOT co-location distances and no audit verdict may be
  based on them. Pair diagnostics below are labelled as such.
- No modelled/synthetic values are presented as measurements.
- This probe writes no database rows; it emits one JSON evidence artifact.

CLI:
    python singapore_probe.py --out ../submission/evidence/singapore-feasibility-probe-2027-01-02.json
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from colocation import haversine_m
from sensors import sensor_community as sc

NEA_PM25_URL = "https://api-open.data.gov.sg/v2/real-time/api/pm25"
PURPLEAIR_URL = "https://api.purpleair.com/v1/sensors"
OPENAQ_LOCATIONS_URL = "https://api.openaq.org/v3/locations?country=SG&limit=100"

# Window for the diagnostic pair check: a recent complete week.
WINDOW_START = datetime(2026, 12, 20, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 12, 26, tzinfo=timezone.utc)
PAIR_DIAGNOSTIC_N = 5


def _get_json(url: str, params: Optional[Dict[str, Any]] = None,
              headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    # NEA's unauthenticated tier rate-limits (429 observed 2027-01-02);
    # back off once per the API's own "try again in 10 seconds" message.
    import time
    with httpx.Client(timeout=60, headers=headers or {}) as client:
        r = None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                r = client.get(url, params=params)
                last_exc = None
                if r.status_code != 429:
                    break
                time.sleep(12)  # NEA unauthenticated tier: retry after 10 s+
            except httpx.HTTPError as e:  # sensor.community drops connections
                last_exc = e
                time.sleep(3 * (attempt + 1))
        if r is None:
            return {"status": None, "body": {"error": repr(last_exc)}}
        return {"status": r.status_code, "body": _safe_json(r)}


def _safe_json(r: httpx.Response) -> Any:
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return {"_raw_prefix": r.text[:300]}


def nea_day(date: str) -> Dict[str, Any]:
    """One day of NEA regional 1-hour PM2.5 via the v2 real-time API."""
    res = _get_json(NEA_PM25_URL, params={"date": date})
    body = res.get("body") or {}
    data = body.get("data") or {}
    items = data.get("items") or []
    regions = [m.get("name") for m in data.get("regionMetadata") or []]
    hours_per_region: Dict[str, int] = {}
    for it in items:
        for reg in (it.get("readings") or {}).get("pm25_one_hourly") or {}:
            hours_per_region[reg] = hours_per_region.get(reg, 0) + 1
    return {
        "date": date,
        "http_status": res["status"],
        "regions": regions,
        "items": len(items),
        "hours_per_region": hours_per_region,
        "label_locations": {
            m.get("name"): m.get("labelLocation")
            for m in data.get("regionMetadata") or []
        },
        "error": body.get("errorMsg"),
    }


def nea_hourly_by_region(date: str) -> Dict[str, Dict[str, float]]:
    """{region: {"YYYY-MM-DD HH:00": pm25}} for one local date (SGT = UTC+8)."""
    res = _get_json(NEA_PM25_URL, params={"date": date})
    out: Dict[str, Dict[str, float]] = {}
    body = res.get("body") or {}
    data = body.get("data") or {}
    for it in data.get("items") or []:
        ts = (it.get("timestamp") or "")[:13].replace("T", " ")
        for reg, v in (it.get("readings") or {}).get("pm25_one_hourly", {}).items():
            out.setdefault(reg, {})[ts] = float(v)
    return out


SG_BBOX = (1.22, 1.48, 103.60, 104.05)  # lat_min, lat_max, lon_min, lon_max
AREA_GRID = [(1.30, 103.75), (1.35, 103.82), (1.42, 103.90),
             (1.30, 103.95), (1.42, 103.72)]


def _raw_area_sensors(lat: float, lon: float, km: float) -> List[Dict[str, Any]]:
    url = sc.AREA_URL.format(lat=lat, lon=lon, km=km)
    res = _get_json(url, headers={"User-Agent": sc.USER_AGENT})
    return res.get("body") if isinstance(res.get("body"), list) else []


def sg_sensor_inventory() -> Dict[str, Any]:
    """Inventory via area grid, not country=SG.

    Observed 2027-01-02: filter/country=SG returns [] while area searches
    around Singapore return live sensors (some registered country=MY just
    across the strait), so the country filter alone is not a reliable
    inventory method here. Raw rows keep the location country field.
    """
    country_res = sc.list_country_pm_sensors("SG")
    by_id: Dict[int, Dict[str, Any]] = {}
    for lat, lon in AREA_GRID:
        for row in _raw_area_sensors(lat, lon, 25):
            sensor = row.get("sensor") or {}
            sid = sensor.get("id")
            if sid is None or sid in by_id:
                continue
            loc = row.get("location") or {}
            values = {v.get("value_type")
                      for v in row.get("sensordatavalues") or []}
            try:
                slat, slon = float(loc["latitude"]), float(loc["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            by_id[sid] = {
                "uid": f"sc:{sid}",
                "lat": slat, "lon": slon,
                "indoor": int(bool(loc.get("indoor"))),
                "country": loc.get("country"),
                "sensor_type": (sensor.get("sensor_type") or {}).get("name"),
                "value_types": sorted(v for v in values if v),
            }
    lat_min, lat_max, lon_min, lon_max = SG_BBOX
    in_sg = [s for s in by_id.values()
             if lat_min <= s["lat"] <= lat_max and lon_min <= s["lon"] <= lon_max]
    outdoor = [s for s in in_sg if not s["indoor"]]
    pm25 = [s for s in outdoor if "P2" in s["value_types"]]
    coords = {(round(s["lat"], 5), round(s["lon"], 5)) for s in outdoor}
    types: Dict[str, int] = {}
    for s in in_sg:
        types[s["sensor_type"] or "unknown"] = \
            types.get(s["sensor_type"] or "unknown", 0) + 1
    return {
        "country_filter_status": country_res.get("status"),
        "country_filter_pm_rows": len(country_res.get("sensors") or []),
        "area_grid_rows_in_sg_bbox": len(in_sg),
        "outdoor_rows_in_sg_bbox": len(outdoor),
        "outdoor_pm25_rows": len(pm25),
        "unique_outdoor_locations": len(coords),
        "sensor_types": types,
        "in_bbox_country_values": sorted(
            {s["country"] for s in in_sg if s["country"]}),
        "outdoor_pm25": sorted(
            ({"uid": s["uid"], "lat": s["lat"], "lon": s["lon"],
              "sensor_type": s["sensor_type"], "country": s["country"]}
             for s in pm25),
            key=lambda s: s["uid"]),
    }


def nearest_label_distances(inventory: Dict[str, Any],
                            label_locations: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Distance from each outdoor PM2.5 sensor to the nearest NEA *label* point.

    These are map-label coordinates (several regions share a longitude), so a
    small distance here does NOT establish co-location with a station.
    """
    rows = []
    for s in inventory.get("outdoor_pm25") or []:
        best = None
        for reg, loc in (label_locations or {}).items():
            if not loc:
                continue
            d = haversine_m(s["lat"], s["lon"],
                            float(loc["latitude"]), float(loc["longitude"]))
            if best is None or d < best[0]:
                best = (d, reg)
        if best:
            rows.append({**s, "nearest_region_label": best[1],
                         "distance_to_label_m": round(best[0], 1)})
    return sorted(rows, key=lambda r: r["distance_to_label_m"])


def pair_diagnostic(sensor: Dict[str, Any], sensor_type: str,
                    nea_by_region: Dict[str, Dict[str, float]],
                    region: str) -> Dict[str, Any]:
    """Sensor hourly PM2.5 vs same-region NEA hourly PM2.5 — diagnostic only.

    Timestamps: sensor.community archive is UTC; NEA timestamps are SGT.
    Converted to a common UTC hour key here. No verdict is issued.
    """
    sid = int(str(sensor["uid"]).split(":")[-1])
    hist = sc.fetch_sensor_history(sid, sensor_type,
                                   WINDOW_START, WINDOW_END)
    ref = nea_by_region.get(region) or {}
    pairs = []
    for h in hist:
        if h["species"] != "PM25":
            continue
        utc_hour = h["timestamp"][:13]  # "YYYY-MM-DD HH"
        # NEA key is SGT wall-time; SGT = UTC+8, so shift the sensor hour +8.
        dt = datetime.strptime(utc_hour, "%Y-%m-%d %H")
        from datetime import timedelta
        sgt = (dt + timedelta(hours=8)).strftime("%Y-%m-%d %H")
        if sgt in ref:
            pairs.append((h["value"], ref[sgt]))
    out: Dict[str, Any] = {
        "uid": sensor["uid"], "region_label": region,
        "distance_to_label_m": sensor.get("distance_to_label_m"),
        "paired_hours": len(pairs),
        "caveat": ("regional NEA aggregate vs single sensor; label-point "
                   "distance is not station co-location; diagnostic only, "
                   "no AeroLoop verdict"),
    }
    if len(pairs) >= 24:
        errs = [a - b for a, b in pairs]
        mae = sum(abs(e) for e in errs) / len(errs)
        bias = sum(errs) / len(errs)
        out.update({"mae_ug_m3": round(mae, 3), "bias_ug_m3": round(bias, 3)})
    return out


def access_checks() -> Dict[str, Any]:
    checks: Dict[str, Any] = {}
    for name, url in (("purpleair_sensors_no_key", PURPLEAIR_URL),
                      ("openaq_locations_no_key", OPENAQ_LOCATIONS_URL)):
        try:
            res = _get_json(url)
            checks[name] = {"http_status": res["status"]}
        except Exception as e:  # noqa: BLE001
            checks[name] = {"error": repr(e)}
    return checks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    today_local = "2026-12-26"  # last complete day in the diagnostic window
    nea = nea_day(today_local)
    inventory = sg_sensor_inventory()
    ranked = nearest_label_distances(inventory, nea.get("label_locations") or {})

    nea_week: Dict[str, Dict[str, float]] = {}
    for offset in range(7):
        from datetime import timedelta
        d = (WINDOW_START.date() + timedelta(days=offset)).isoformat()
        # NEA `date` selects SGT calendar days; fetch SGT day covering UTC window
        for dd in {d, (WINDOW_START.date() + timedelta(days=offset + 1)).isoformat()}:
            day = nea_hourly_by_region(dd)
            for reg, hours in day.items():
                nea_week.setdefault(reg, {}).update(hours)

    diagnostics = []
    for s in ranked[:PAIR_DIAGNOSTIC_N]:
        stype = (s.get("sensor_type") or "SDS011").upper()
        try:
            diagnostics.append(pair_diagnostic(
                s, stype, nea_week, s["nearest_region_label"]))
        except Exception as e:  # noqa: BLE001
            diagnostics.append({"uid": s["uid"], "error": repr(e)})

    evidence = {
        "kind": "aeroloop-singapore-feasibility-probe-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "window_utc": [WINDOW_START.date().isoformat(),
                       WINDOW_END.date().isoformat()],
        "nea_reference": {
            **nea,
            "note": ("region-level readings; lat/lon are labelLocation map "
                     "labels, not station coordinates"),
        },
        "sensor_community_sg": {
            k: v for k, v in inventory.items() if k != "outdoor_pm25"},
        "nearest_to_region_labels": ranked,
        "pair_diagnostics_regional_not_colocation": diagnostics,
        "access_checks_no_credentials": access_checks(),
        "sources": {
            "nea": NEA_PM25_URL + "?date=YYYY-MM-DD",
            "sensor_community": sc.COUNTRY_URL.format(cc="SG"),
            "sensor_history": "archive.sensor.community daily CSVs",
        },
        "verdict_basis": (
            "AeroLoop verified tier requires an outdoor sensor within 500 m "
            "of a qualifying reference *station*. NEA open data publishes no "
            "station coordinates, so label-point distances cannot establish "
            "that tier. See docs/research/singapore-feasibility-2027-01.md."
        ),
    }
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2, sort_keys=True)
    print(json.dumps({
        "nea_items": evidence["nea_reference"]["items"],
        "hours_per_region": evidence["nea_reference"]["hours_per_region"],
        "sg_outdoor_pm25_rows": evidence["sensor_community_sg"]["outdoor_pm25_rows"],
        "sg_unique_outdoor_locations": evidence["sensor_community_sg"]["unique_outdoor_locations"],
        "nearest_label_m": [r["distance_to_label_m"] for r in ranked[:5]],
        "diagnostics": diagnostics,
        "access": evidence["access_checks_no_credentials"],
    }, indent=2))


if __name__ == "__main__":
    main()
