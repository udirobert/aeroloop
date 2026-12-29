from datetime import datetime, timedelta, timezone

import uganda_mendeley_probe as probe


def lowcost_csv(rows, calibrated=False):
    lines = ["timestamp,pm2_5,pm10,site_id,site_latitude,site_longitude"]
    for row in rows:
        if len(row) == 2:
            ts, value = row
            site_id, lat, lon = "site_88", 0.332947, 32.568017
        else:
            ts, value, site_id, lat, lon = row
        lines.append(f"{ts},{value},{value + 2},{site_id},{lat},{lon}")
    return ("\n".join(lines) + "\n").encode()


def reference_csv(rows):
    lines = ["timestamp,pm2_5,site_id,site_latitude,site_longitude"]
    for ts, value in rows:
        lines.append(f"{ts},{value},site_88,0.332947,32.568017")
    return ("\n".join(lines) + "\n").encode()


def hourly_rows(offset):
    start = datetime(2020, 7, 15, tzinfo=timezone.utc)
    rows = []
    for index in range(24):
        ts = (start + timedelta(hours=index)).strftime("%Y-%m-%d %H:%M")
        rows.append((ts, 20.0 + index % 5 + offset))
    return rows


def test_haversine_zero_and_short_distance():
    assert probe.haversine_m(0.332947, 32.568017, 0.332947, 32.568017) == 0
    assert probe.haversine_m(0.332947, 32.568017, 0.334115, 32.569185) < 250


def test_analyze_csv_bytes_compares_versions_against_reference():
    reference_rows = hourly_rows(0.0)
    v1_rows = [(ts, value + 10.0) for ts, value in reference_rows]
    v2_rows = [(ts, value + 1.0) for ts, value in reference_rows]

    result = probe.analyze_csv_bytes(
        lowcost_csv(v1_rows),
        lowcost_csv(v2_rows),
        reference_csv(reference_rows),
        min_days=1,
    )

    assert result["reference"]["site_id"] == "site_88"
    assert result["candidate_count"] == 1
    candidate = result["candidates"][0]
    assert candidate["distance_to_reference_m"] == 0.0
    assert candidate["v1"]["comparison"]["paired_hours"] == 24
    assert candidate["v1"]["comparison"]["score"]["hourly"]["mae"] == 10.0
    assert candidate["v2"]["comparison"]["score"]["hourly"]["mae"] == 1.0
    assert candidate["version_delta_v1_minus_v2"]["mean_delta"] == 9.0
    assert "rmse_le_7_or_nrmse_le_30pct" in candidate["v1"]["comparison"]["failed_epa_checks"]
    assert result["duplicate_series_groups"] == []




def test_time_split_ablation_uses_earlier_rows_to_correct_later_rows():
    start = datetime(2020, 7, 15, tzinfo=timezone.utc)
    reference = {}
    subject = {}
    calibrated = {}
    for index in range(100):
        ts = (start + timedelta(hours=index)).strftime("%Y-%m-%d %H:%M")
        actual = 20.0 + (index % 7)
        reference[ts] = actual
        subject[ts] = actual + 10.0
        calibrated[ts] = actual + 1.0

    result = probe.time_split_ablation(subject, reference, v2_subject=calibrated, fractions=(0.5,))

    assert result["status"] == "completed"
    row = result["results"][0]
    assert row["tune_rows"] == 50
    assert row["holdout_rows"] == 50
    assert row["params"]["scale"] == 1.0
    assert row["params"]["bias"] == -10.0
    assert row["v1_uncorrected_holdout"]["mae"] == 10.0
    assert row["v1_scale_bias_corrected_holdout"]["mae"] == 0.0
    assert row["v2_calibrated_context_same_holdout"]["mae"] == 1.0




def test_duplicate_series_canonical_prefers_nearest_reference_site():
    reference_rows = hourly_rows(0.0)
    v1_rows = [(ts, value + 10.0) for ts, value in reference_rows]
    duplicate_rows = [
        (ts, value + 10.0, "site_105", 0.333947, 32.568017)
        for ts, value in reference_rows
    ]
    v2_rows = [(ts, value + 1.0) for ts, value in reference_rows]

    result = probe.analyze_csv_bytes(
        lowcost_csv(v1_rows + duplicate_rows),
        lowcost_csv(v2_rows),
        reference_csv(reference_rows),
        min_days=1,
    )

    assert result["candidate_count"] == 2
    by_site = {candidate["site_id"]: candidate for candidate in result["candidates"]}
    assert by_site["site_88"]["v1"]["duplicate_series_group_canonical_site"] == "site_88"
    assert by_site["site_88"]["time_split_ablation"]["status"] in {"completed", "insufficient_overlap"}
    assert by_site["site_105"]["time_split_ablation"]["status"] == "skipped_duplicate_series"
    assert result["duplicate_series_groups"][0]["site_ids"] == ["site_105", "site_88"]


def test_inventory_file_roles():
    assert probe.inventory_file_role("low_cost_hourly_airquality_data.csv") == "low_cost"
    assert probe.inventory_file_role("lowcost_hourly_airquality_data.csv") == "low_cost"
    assert probe.inventory_file_role("reference_grade_monitor_hourly_airquality_data.csv") == "reference"
    assert probe.inventory_file_role("README.txt") is None
