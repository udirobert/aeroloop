"""Build the small public evidence snapshot behind the East Africa page.

The page must be fast and honest on a phone. This module distils the public
Uganda Mendeley CSVs into daily means plus one high-overlap hourly window,
while preserving the provenance and circularity caveats that prevent the probe
from being over-read as a verdict.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from uganda_mendeley_probe import (
    PUBLIC_API,
    analyze_csv_bytes,
    collect_pm25_series,
    download_inventory,
    fetch_json,
    public_inventory,
    reference_index,
    utcnow_iso,
)

SNAPSHOT_KIND = "aeroloop-east-africa-public-evidence-v1"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M"


def parse_dataset_hour(value: str) -> datetime:
    dt = datetime.strptime(value.strip(), TIMESTAMP_FORMAT)
    return dt.replace(tzinfo=timezone.utc)


def dataset_hour_key(dt: datetime) -> str:
    return dt.strftime(TIMESTAMP_FORMAT)


def iso_hour(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def mean(values: list[float]) -> Optional[float]:
    if not values:
        return None
    return round(sum(values) / len(values), 3)


def daily_means(series: Mapping[str, float]) -> Dict[str, Dict[str, Any]]:
    grouped: Dict[str, list[float]] = {}
    for timestamp, value in series.items():
        if value < 0:
            continue
        grouped.setdefault(timestamp[:10], []).append(value)
    return {
        day: {"value": mean(values), "hours": len(values)}
        for day, values in sorted(grouped.items())
    }


def merged_daily_series(
    v1: Mapping[str, float],
    v2: Mapping[str, float],
    reference: Mapping[str, float],
) -> list[Dict[str, Any]]:
    v1_daily = daily_means(v1)
    v2_daily = daily_means(v2)
    reference_daily = daily_means(reference)
    rows = []
    for day in sorted(set(v1_daily) | set(v2_daily) | set(reference_daily)):
        rows.append({
            "date": day,
            "reference": reference_daily.get(day, {}).get("value"),
            "v1": v1_daily.get(day, {}).get("value"),
            "v2": v2_daily.get(day, {}).get("value"),
            "reference_hours": reference_daily.get(day, {}).get("hours", 0),
            "v1_hours": v1_daily.get(day, {}).get("hours", 0),
            "v2_hours": v2_daily.get(day, {}).get("hours", 0),
        })
    return rows


def choose_high_overlap_window(
    v1: Mapping[str, float],
    v2: Mapping[str, float],
    reference: Mapping[str, float],
    *,
    days: int = 14,
) -> tuple[datetime, datetime, int, float]:
    reference_days = sorted({timestamp[:10] for timestamp in reference})
    if not reference_days:
        raise ValueError("reference series is empty")
    best_start = datetime.fromisoformat(reference_days[0]).replace(tzinfo=timezone.utc)
    best_overlap = -1
    for day in reference_days:
        start = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
        overlap = 0
        for hour in range(days * 24):
            key = dataset_hour_key(start + timedelta(hours=hour))
            if key in v1 and key in v2 and key in reference:
                overlap += 1
        if overlap > best_overlap:
            best_overlap = overlap
            best_start = start
    best_end = best_start + timedelta(days=days)
    completeness = best_overlap / (days * 24)
    return best_start, best_end, best_overlap, completeness


def hourly_window_rows(
    v1: Mapping[str, float],
    v2: Mapping[str, float],
    reference: Mapping[str, float],
    start: datetime,
    end: datetime,
) -> list[Dict[str, Any]]:
    rows = []
    dt = start
    while dt < end:
        key = dataset_hour_key(dt)
        rows.append({
            "timestamp": iso_hour(dt),
            "reference": reference.get(key),
            "v1": v1.get(key),
            "v2": v2.get(key),
        })
        dt += timedelta(hours=1)
    return rows


def rounded_hourly_metrics(comparison: Mapping[str, Any]) -> Dict[str, Any]:
    hourly = comparison["score"]["hourly"]
    return {
        "paired_hours": comparison["paired_hours"],
        "mae": round(hourly["mae"], 3),
        "rmse": round(hourly["rmse"], 3),
        "bias": round(hourly["bias"], 3),
    }


def first_time_split(candidate: Mapping[str, Any]) -> Dict[str, Any]:
    row = next(
        item for item in candidate["time_split_ablation"]["results"]
        if item["fraction"] == 0.2 and item["status"] == "completed"
    )
    return {
        "fraction": row["fraction"],
        "tune_rows": row["tune_rows"],
        "holdout_rows": row["holdout_rows"],
        "tune_window": row["tune_window"],
        "holdout_window": row["holdout_window"],
        "params": row["params"],
        "v1_uncorrected_holdout": row["v1_uncorrected_holdout"],
        "v1_scale_bias_corrected_holdout": row["v1_scale_bias_corrected_holdout"],
        "v2_calibrated_context_same_holdout": row.get("v2_calibrated_context_same_holdout"),
    }


def build_snapshot(payloads: Mapping[tuple[str, str], bytes], inventory: Mapping[str, Any]) -> Dict[str, Any]:
    analysis = analyze_csv_bytes(
        payloads[("1", "low_cost")],
        payloads[("2", "low_cost")],
        payloads[("1", "reference")],
    )
    candidate = next(item for item in analysis["candidates"] if item["site_id"] == "site_88")
    v1_series = collect_pm25_series(payloads[("1", "low_cost")], ["site_88"])["site_88"]
    v2_series = collect_pm25_series(payloads[("2", "low_cost")], ["site_88"])["site_88"]

    # Reuse the reference parser's series rather than trusting site_88's low-cost
    # series as reference: they happen to share a site id and coordinates.
    reference_series = reference_index(payloads[("1", "reference")])["site_88"]["series"]

    start, end, overlap_hours, overlap_fraction = choose_high_overlap_window(
        v1_series, v2_series, reference_series)
    meta_v1 = fetch_json(f"{PUBLIC_API}?version=1")
    meta_v2 = fetch_json(f"{PUBLIC_API}?version=2")

    return {
        "kind": SNAPSHOT_KIND,
        "generated_at": utcnow_iso(),
        "dataset": {
            "mendeley_id": "r3hgnrb73w",
            "title": (
                "Seeing the air in detail: hyperlocal air quality dataset collected "
                "from spatially distributed AirQo network"
            ),
            "attribution": "Richard Sserunjogi and contributors; Makerere University; AirQo",
            "license": "CC BY 4.0",
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "version_dois": {"1": "10.17632/r3hgnrb73w.1", "2": "10.17632/r3hgnrb73w.2"},
            "version_publish_dates": {
                "1": meta_v1.get("publish_date"),
                "2": meta_v2.get("publish_date"),
            },
            "metadata_descriptions": {
                "1": meta_v1.get("description"),
                "2": meta_v2.get("description"),
            },
            "timestamp_timezone": "UTC",
            "files": inventory["versions"],
        },
        "site": {
            "site_id": "site_88",
            "country": "Uganda",
            "latitude": candidate["v1"]["latitude"],
            "longitude": candidate["v1"]["longitude"],
            "reference_instrument": "Met One BAM-1022",
            "low_cost_hardware": "dual Plantower PMS5003 sensors (per dataset metadata)",
            "species": "PM25",
            "distance_to_reference_m": candidate["distance_to_reference_m"],
        },
        "probe": {
            "evidence_artifact": "submission/evidence/uganda-mendeley-airqo-probe-2026-12-29.json",
            "status": "evidence_probe_not_audit_verdict",
            "version1_status": "appears_pre_calibration_or_less_processed_unconfirmed",
            "version2_status": "metadata_explicitly_labels_low_cost_series_calibrated",
            "circularity_warning": (
                "Version 2 is not independent validation of AirQo's calibration because the "
                "published calibration work used BAM-collocated data overlapping this period/network."
            ),
            "trust_standard_note": (
                "EPA-style trust scores are indicative comparisons, not certification."
            ),
        },
        "metrics": {
            "v1_vs_reference": rounded_hourly_metrics(candidate["v1"]["comparison"]),
            "v2_vs_reference": rounded_hourly_metrics(candidate["v2"]["comparison"]),
            "v1_epa_style": {
                "status": candidate["v1"]["comparison"]["status"],
                "failed_checks": candidate["v1"]["comparison"]["failed_epa_checks"],
                "valid_days": candidate["v1"]["comparison"]["score"]["n_days"],
                "total_days": candidate["v1"]["comparison"]["score"]["total_days"],
            },
            "v2_epa_style": {
                "status": candidate["v2"]["comparison"]["status"],
                "failed_checks": candidate["v2"]["comparison"]["failed_epa_checks"],
                "valid_days": candidate["v2"]["comparison"]["score"]["n_days"],
                "total_days": candidate["v2"]["comparison"]["score"]["total_days"],
            },
            "time_split_20pct": first_time_split(candidate),
        },
        "daily_series": merged_daily_series(v1_series, v2_series, reference_series),
        "hourly_window": {
            "start": iso_hour(start),
            "end": iso_hour(end),
            "selection": "highest triple-overlap 14-day window; earliest window wins ties",
            "triple_overlap_hours": overlap_hours,
            "triple_overlap_fraction": round(overlap_fraction, 4),
            "points": hourly_window_rows(v1_series, v2_series, reference_series, start, end),
        },
        "caveats": [
            "This is a public-data evidence probe, not an AeroLoop audit verdict.",
            "Version 1 is not labelled calibrated, but it is not yet confirmed as raw sensor output.",
            "Version 2 is calibrated output and may be circular/in-sample relative to this reference period.",
            "Version 1 contains exactly duplicate series under site_88 and site_105; they are not independent sensors.",
            (
                "Version 2 site coordinates shift hundreds of metres from version 1; "
                "exact collocation metadata is unresolved."
            ),
            "The reference file is PM2.5-only. This evidence says nothing directly about construction PM10.",
            "EPA-style completeness reflects valid days across a long sparse window, not sensor accuracy by itself.",
        ],
    }


def run(out: Path, *, replace: bool = False) -> Dict[str, Any]:
    if out.exists() and not replace:
        raise SystemExit(f"refusing to overwrite existing output: {out}")
    inventory = public_inventory()
    payloads, checks = download_inventory(inventory)
    if not all(check["sha256_matches"] and check["size_matches"] for check in checks.values()):
        raise SystemExit("Mendeley download hash check failed")
    snapshot = build_snapshot(payloads, inventory)
    snapshot["integrity"] = {"all_download_hashes_match": True, "checks": checks}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    return snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the public East Africa evidence snapshot")
    parser.add_argument("--out", required=True, help="write public snapshot JSON here")
    parser.add_argument("--replace", action="store_true", help="overwrite an existing output file")
    args = parser.parse_args()
    snapshot = run(Path(args.out), replace=args.replace)
    print(json.dumps({
        "status": "written",
        "out": args.out,
        "daily_rows": len(snapshot["daily_series"]),
        "hourly_rows": len(snapshot["hourly_window"]["points"]),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
