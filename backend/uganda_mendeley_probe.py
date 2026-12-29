"""Verification probe for the public Uganda AirQo/Mendeley collocation dataset.

The probe downloads only the small public CSVs for dataset r3hgnrb73w, verifies
their hashes against Mendeley's public metadata, identifies low-cost sites near
the BAM reference site, and compares version 1 and version 2 against reference
PM2.5. It deliberately does not claim that version 1 is raw: current metadata
only supports the narrower conclusion that version 1 appears to be the
pre-calibration or less-processed series until the authors confirm provenance.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Mapping, Optional, Tuple

import trust

DATASET_ID = "r3hgnrb73w"
DATASET_DOI_V1 = "10.17632/r3hgnrb73w.1"
DATASET_DOI_V2 = "10.17632/r3hgnrb73w.2"
PUBLIC_API = f"https://data.mendeley.com/public-api/datasets/{DATASET_ID}"
USER_AGENT = "AeroLoop-uganda-mendeley-probe/0.1 (+https://github.com/udirobert/aeroloop)"
PROBE_KIND = "aeroloop-uganda-mendeley-probe-v1"

Series = Dict[str, float]
SiteMap = Dict[str, Dict[str, Any]]


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=180) as response:
        return response.read()


def fetch_json(url: str) -> Any:
    return json.loads(fetch_bytes(url).decode("utf-8"))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def iter_csv_rows(data: bytes) -> Iterator[Mapping[str, str]]:
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", newline="") as text:
        yield from csv.DictReader(text)


def canonical_timestamp(value: str) -> str:
    return value.strip().replace(" ", "T") + "Z"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def lowcost_site_index(data: bytes) -> SiteMap:
    sites: SiteMap = {}
    for row in iter_csv_rows(data):
        site_id = row.get("site_id", "")
        if not site_id:
            continue
        site = sites.setdefault(site_id, {
            "site_id": site_id,
            "rows": 0,
            "pm2_5_rows": 0,
            "pm10_rows": 0,
            "latitude": parse_float(row.get("site_latitude")),
            "longitude": parse_float(row.get("site_longitude")),
        })
        site["rows"] += 1
        if parse_float(row.get("pm2_5")) is not None:
            site["pm2_5_rows"] += 1
        if parse_float(row.get("pm10")) is not None:
            site["pm10_rows"] += 1
    return sites


def reference_index(data: bytes) -> SiteMap:
    refs: SiteMap = {}
    for row in iter_csv_rows(data):
        site_id = row.get("site_id", "")
        if not site_id:
            continue
        ref = refs.setdefault(site_id, {
            "site_id": site_id,
            "rows": 0,
            "latitude": parse_float(row.get("site_latitude")),
            "longitude": parse_float(row.get("site_longitude")),
            "series": {},
        })
        ref["rows"] += 1
        value = parse_float(row.get("pm2_5"))
        timestamp = row.get("timestamp", "")
        if timestamp and value is not None:
            ref["series"][timestamp] = value
    return refs


def collect_pm25_series(data: bytes, wanted_sites: Iterable[str]) -> Dict[str, Series]:
    wanted = set(wanted_sites)
    out: Dict[str, Series] = {site_id: {} for site_id in wanted}
    for row in iter_csv_rows(data):
        site_id = row.get("site_id", "")
        if site_id not in wanted:
            continue
        timestamp = row.get("timestamp", "")
        value = parse_float(row.get("pm2_5"))
        if timestamp and value is not None:
            out[site_id][timestamp] = value
    return out


def compare_series(
    subject: Series,
    reference: Series,
    *,
    min_days: Optional[int] = None,
) -> Dict[str, Any]:
    keys = sorted(set(subject) & set(reference))
    triples = [(canonical_timestamp(ts), subject[ts], reference[ts]) for ts in keys]
    score = trust.score_triples(triples, species="PM25", min_days=min_days)
    return {
        "paired_hours": len(keys),
        "first_overlap": canonical_timestamp(keys[0]) if keys else None,
        "last_overlap": canonical_timestamp(keys[-1]) if keys else None,
        "status": score["status"],
        "failed_epa_checks": [name for name, passed in score["epa_checks"].items() if not passed],
        "score": score,
    }


def basic_difference(a: Series, b: Series) -> Dict[str, Any]:
    keys = sorted(set(a) & set(b))
    if not keys:
        return {"paired_hours": 0, "mean_abs_delta": None, "mean_delta": None, "max_abs_delta": None}
    deltas = [a[key] - b[key] for key in keys]
    return {
        "paired_hours": len(keys),
        "mean_abs_delta": round(sum(abs(delta) for delta in deltas) / len(deltas), 3),
        "mean_delta": round(sum(deltas) / len(deltas), 3),
        "max_abs_delta": round(max(abs(delta) for delta in deltas), 3),
    }


def series_fingerprint(series: Series) -> str:
    digest = hashlib.sha256()
    for key in sorted(series):
        digest.update(key.encode("utf-8"))
        digest.update(b"\0")
        digest.update(repr(series[key]).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def window(series: Series) -> Dict[str, Optional[str]]:
    if not series:
        return {"start": None, "end": None}
    keys = sorted(series)
    return {"start": canonical_timestamp(keys[0]), "end": canonical_timestamp(keys[-1])}


def valid_paired_rows(subject: Series, reference: Series) -> list[Tuple[str, float, float]]:
    rows = []
    for key in sorted(set(subject) & set(reference)):
        sv = subject[key]
        rv = reference[key]
        if sv >= 0 and rv >= 0:
            rows.append((key, sv, rv))
    return rows


def fit_linear_scale_bias(rows: list[Tuple[str, float, float]]) -> Dict[str, float]:
    xs = [row[1] for row in rows]
    ys = [row[2] for row in rows]
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    scale = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 1.0
    return {"scale": scale, "bias": my - scale * mx}


def prediction_metrics(rows: list[Tuple[str, float, float]]) -> Dict[str, Any]:
    if not rows:
        return {"n": 0, "mae": None, "rmse": None, "bias": None}
    errors = [predicted - actual for _, predicted, actual in rows]
    return {
        "n": len(rows),
        "mae": round(sum(abs(error) for error in errors) / len(errors), 3),
        "rmse": round((sum(error * error for error in errors) / len(errors)) ** 0.5, 3),
        "bias": round(sum(errors) / len(errors), 3),
    }


def evaluate_linear(
    rows: list[Tuple[str, float, float]],
    params: Mapping[str, float],
) -> list[Tuple[str, float, float]]:
    return [
        (ts, params["scale"] * subject + params["bias"], reference)
        for ts, subject, reference in rows
    ]


def time_split_ablation(
    v1_subject: Series,
    reference: Series,
    *,
    v2_subject: Optional[Series] = None,
    fractions: Tuple[float, ...] = (0.2, 0.5, 0.8),
) -> Dict[str, Any]:
    rows = valid_paired_rows(v1_subject, reference)
    result: Dict[str, Any] = {
        "status": "completed" if rows else "insufficient_overlap",
        "basis": (
            "earliest chronological paired rows fit a deterministic scale+bias correction; "
            "later rows are the holdout for that fraction"
        ),
        "fractions": list(fractions),
        "paired_rows": len(rows),
        "negative_pairs_excluded": len(set(v1_subject) & set(reference)) - len(rows),
        "results": [],
        "integrity_notes": [
            "fixed diagnostic fractions only; holdout rows are never used to fit the correction",
            "version 2 calibrated output is contextual and remains potentially circular/in-sample",
            "this is not a certification or a claim that version 1 is raw",
        ],
    }
    if not rows:
        return result

    for fraction in fractions:
        tune_count = int(math.ceil(len(rows) * fraction))
        tune_count = max(2, min(len(rows) - 1, tune_count))
        tune = rows[:tune_count]
        holdout = rows[tune_count:]
        if len(holdout) < 2:
            result["results"].append({
                "fraction": fraction,
                "status": "insufficient_later_holdout",
                "tune_rows": len(tune),
                "holdout_rows": len(holdout),
            })
            continue
        params = fit_linear_scale_bias(tune)
        row: Dict[str, Any] = {
            "fraction": fraction,
            "status": "completed",
            "tune_rows": len(tune),
            "holdout_rows": len(holdout),
            "tune_window": {"start": canonical_timestamp(tune[0][0]), "end": canonical_timestamp(tune[-1][0])},
            "holdout_window": {"start": canonical_timestamp(holdout[0][0]), "end": canonical_timestamp(holdout[-1][0])},
            "params": {"scale": round(params["scale"], 6), "bias": round(params["bias"], 6)},
            "v1_uncorrected_holdout": prediction_metrics(
                [(ts, subject, reference_value) for ts, subject, reference_value in holdout]),
            "v1_scale_bias_corrected_holdout": prediction_metrics(evaluate_linear(holdout, params)),
        }
        if v2_subject is not None:
            v2_rows = []
            holdout_by_ts = {ts: reference_value for ts, _, reference_value in holdout}
            for ts in sorted(set(v2_subject) & set(holdout_by_ts)):
                reference_value = holdout_by_ts[ts]
                subject_value = v2_subject[ts]
                if subject_value >= 0 and reference_value >= 0:
                    v2_rows.append((ts, subject_value, reference_value))
            row["v2_calibrated_context_same_holdout"] = prediction_metrics(v2_rows)
        result["results"].append(row)
    return result


def inventory_file_role(filename: str) -> Optional[str]:
    lowered = filename.lower()
    if lowered.startswith("low") and "airquality" in lowered:
        return "low_cost"
    if lowered.startswith("reference"):
        return "reference"
    return None


def public_inventory() -> Dict[str, Any]:
    inventory: Dict[str, Any] = {"versions": {}, "files": {}}
    for version in ("1", "2"):
        url = f"{PUBLIC_API}/files?folder_id=root&version={version}"
        files = fetch_json(url)
        version_files = {}
        for item in files:
            role = inventory_file_role(item.get("filename", ""))
            if role is None:
                continue
            details = item["content_details"]
            record = {
                "filename": item["filename"],
                "file_id": item["id"],
                "size": item["size"],
                "sha256": details.get("sha256_hash"),
                "download_url": details.get("download_url"),
            }
            version_files[role] = record
            inventory["files"][item["id"]] = record
        inventory["versions"][version] = version_files
    return inventory


def download_inventory(inventory: Mapping[str, Any]) -> Tuple[Dict[Tuple[str, str], bytes], Dict[str, Any]]:
    payloads: Dict[Tuple[str, str], bytes] = {}
    checks = {}
    cache: Dict[str, bytes] = {}
    for version, files in sorted(inventory["versions"].items()):
        for role, meta in sorted(files.items()):
            file_id = meta["file_id"]
            if file_id not in cache:
                cache[file_id] = fetch_bytes(meta["download_url"])
            data = cache[file_id]
            digest = sha256_bytes(data)
            checks[f"v{version}:{role}"] = {
                "filename": meta["filename"],
                "file_id": file_id,
                "size": len(data),
                "expected_size": meta["size"],
                "sha256": digest,
                "expected_sha256": meta["sha256"],
                "size_matches": len(data) == meta["size"],
                "sha256_matches": digest == meta["sha256"],
            }
            payloads[(version, role)] = data
    return payloads, checks


def analyze_csv_bytes(
    v1_lowcost: bytes,
    v2_lowcost: bytes,
    reference_csv: bytes,
    *,
    max_distance_m: float = 500.0,
    min_days: Optional[int] = None,
) -> Dict[str, Any]:
    references = reference_index(reference_csv)
    if len(references) != 1:
        raise ValueError(f"expected exactly one reference site, found {len(references)}")
    reference_id = sorted(references)[0]
    reference = references[reference_id]
    reference_series = reference["series"]
    ref_lat = reference["latitude"]
    ref_lon = reference["longitude"]
    if ref_lat is None or ref_lon is None:
        raise ValueError("reference site has no valid coordinates")

    v1_sites = lowcost_site_index(v1_lowcost)
    v2_sites = lowcost_site_index(v2_lowcost)
    candidates = []
    for site_id, site in v1_sites.items():
        lat = site.get("latitude")
        lon = site.get("longitude")
        if lat is None or lon is None:
            continue
        distance = haversine_m(lat, lon, ref_lat, ref_lon)
        if distance <= max_distance_m:
            candidates.append((distance, site_id))
    candidates.sort()
    candidate_ids = [site_id for _, site_id in candidates]

    v1_series = collect_pm25_series(v1_lowcost, candidate_ids)
    v2_series = collect_pm25_series(v2_lowcost, candidate_ids)
    candidate_results = []
    for distance, site_id in candidates:
        v1_site = v1_sites[site_id]
        v2_site = v2_sites.get(site_id)
        v1_fingerprint = series_fingerprint(v1_series[site_id])
        item = {
            "site_id": site_id,
            "distance_to_reference_m": round(distance, 1),
            "v1": {
                "rows": v1_site["rows"],
                "pm2_5_rows": v1_site["pm2_5_rows"],
                "pm10_rows": v1_site["pm10_rows"],
                "latitude": v1_site.get("latitude"),
                "longitude": v1_site.get("longitude"),
                "series_fingerprint_sha256": v1_fingerprint,
                "window": window(v1_series[site_id]),
                "comparison": compare_series(
                    v1_series[site_id], reference_series, min_days=min_days),
            },
            "v2": None,
            "version_delta_v1_minus_v2": None,
        }
        if v2_site is not None:
            v2_lat = v2_site.get("latitude")
            v2_lon = v2_site.get("longitude")
            v2_distance = None
            coordinate_shift = None
            if v2_lat is not None and v2_lon is not None:
                v2_distance = round(haversine_m(v2_lat, v2_lon, ref_lat, ref_lon), 1)
                coordinate_shift = round(haversine_m(
                    v1_site["latitude"], v1_site["longitude"], v2_lat, v2_lon), 1)
            item["v2"] = {
                "rows": v2_site["rows"],
                "pm2_5_rows": v2_site["pm2_5_rows"],
                "pm10_rows": v2_site["pm10_rows"],
                "latitude": v2_lat,
                "longitude": v2_lon,
                "distance_to_reference_m": v2_distance,
                "coordinate_shift_from_v1_m": coordinate_shift,
                "series_fingerprint_sha256": series_fingerprint(v2_series[site_id]),
                "window": window(v2_series[site_id]),
                "comparison": compare_series(
                    v2_series[site_id], reference_series, min_days=min_days),
            }
            item["version_delta_v1_minus_v2"] = basic_difference(v1_series[site_id], v2_series[site_id])
        candidate_results.append(item)

    fingerprints: Dict[str, list] = {}
    for item in candidate_results:
        fingerprints.setdefault(item["v1"]["series_fingerprint_sha256"], []).append(item["site_id"])
    duplicate_groups = [
        {"series_fingerprint_sha256": fingerprint, "site_ids": sorted(site_ids)}
        for fingerprint, site_ids in sorted(fingerprints.items()) if len(site_ids) > 1
    ]
    distance_by_site = {item["site_id"]: item["distance_to_reference_m"] for item in candidate_results}
    canonical_by_fingerprint = {
        fingerprint: min(site_ids, key=lambda site_id: (distance_by_site[site_id], site_id))
        for fingerprint, site_ids in fingerprints.items()
    }
    for item in candidate_results:
        fingerprint = item["v1"]["series_fingerprint_sha256"]
        canonical = canonical_by_fingerprint[fingerprint]
        is_duplicate = len(fingerprints[fingerprint]) > 1
        item["v1"]["duplicate_series_group_canonical_site"] = canonical
        item["v1"]["shares_exact_series_with_other_candidate"] = is_duplicate
        site_id = item["site_id"]
        if is_duplicate and site_id != canonical:
            item["time_split_ablation"] = {
                "status": "skipped_duplicate_series",
                "canonical_site": canonical,
            }
        else:
            item["time_split_ablation"] = time_split_ablation(
                v1_series[site_id],
                reference_series,
                v2_subject=v2_series.get(site_id),
            )

    return {
        "reference": {
            "site_id": reference_id,
            "rows": reference["rows"],
            "paired_series_hours": len(reference_series),
            "latitude": ref_lat,
            "longitude": ref_lon,
            "window": window(reference_series),
            "species": "PM25",
        },
        "colocation_max_distance_m": max_distance_m,
        "candidate_count": len(candidate_results),
        "candidates": candidate_results,
        "duplicate_series_groups": duplicate_groups,
        "duplicate_series_warning": (
            "exactly identical v1 series under multiple site ids may be duplicate metadata or the "
            "same physical device; do not count them as independent sensors"
        ),
        "coordinate_quality_warning": (
            "candidate inclusion uses v1 coordinates; v2 metadata shifts some site coordinates by "
            "hundreds of metres. Treat exact collocation distance as unconfirmed until the authors "
            "explain which coordinate vintage is correct"
        ),
    }


def build_probe_report(
    analysis: Mapping[str, Any],
    inventory: Mapping[str, Any],
    hash_checks: Mapping[str, Any],
) -> Dict[str, Any]:
    all_hashes_ok = all(
        check["sha256_matches"] and check["size_matches"] for check in hash_checks.values())
    return {
        "kind": PROBE_KIND,
        "generated_at": utcnow_iso(),
        "dataset": {
            "mendeley_id": DATASET_ID,
            "version_dois": {"1": DATASET_DOI_V1, "2": DATASET_DOI_V2},
            "license": "CC BY 4.0",
            "title": (
                "Seeing the air in detail: hyperlocal air quality dataset collected "
                "from spatially distributed AirQo network"
            ),
            "versions": inventory["versions"],
        },
        "integrity": {
            "all_download_hashes_match": all_hashes_ok,
            "checks": hash_checks,
        },
        "species_scope": {
            "audited_species": "PM25",
            "pm10_status": "not_evaluated_reference_file_has_no_pm10_column",
        },
        "provenance_assessment": {
            "version1_status": "appears_pre_calibration_or_less_processed_unconfirmed",
            "version2_status": "metadata_explicitly_labels_low_cost_series_calibrated",
            "evidence": [
                "version 1 metadata does not use the word calibrated, while version 2 metadata does",
                "version 1 and version 2 low-cost values differ on overlapping timestamps",
                "version 2 is much closer to the BAM reference at the collocated site",
            ],
            "required_before_public_claim": (
                "confirm with AirQo/Makerere whether version 1 is raw dual-PMS5003 output "
                "or an intermediate processed series"
            ),
        },
        "circularity_warning": (
            "version 2 must not be presented as independent validation of AirQo's calibration: "
            "the published calibration work used BAM-collocated data overlapping this period/network. "
            "It can still be shown separately as vendor/network-calibrated output with that caveat."
        ),
        "trust_standard_note": (
            "trust scores are indicative comparisons against US EPA 24-hour sensor targets, "
            "not certification"
        ),
        "analysis": analysis,
    }


def run_probe(out: Path, *, replace: bool = False, max_distance_m: float = 500.0) -> Dict[str, Any]:
    if out.exists() and not replace:
        raise SystemExit(f"refusing to overwrite existing output: {out}")
    inventory = public_inventory()
    payloads, checks = download_inventory(inventory)
    analysis = analyze_csv_bytes(
        payloads[("1", "low_cost")],
        payloads[("2", "low_cost")],
        payloads[("1", "reference")],
        max_distance_m=max_distance_m,
    )
    report = build_probe_report(analysis, inventory, checks)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe the public Uganda AirQo/Mendeley collocation dataset")
    parser.add_argument("--out", required=True, help="write probe evidence JSON here")
    parser.add_argument("--replace", action="store_true", help="overwrite an existing output file")
    parser.add_argument("--max-distance-m", type=float, default=500.0)
    args = parser.parse_args()
    report = run_probe(Path(args.out), replace=args.replace, max_distance_m=args.max_distance_m)
    print(json.dumps({
        "status": "written",
        "out": args.out,
        "candidate_count": report["analysis"]["candidate_count"],
        "all_download_hashes_match": report["integrity"]["all_download_hashes_match"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
