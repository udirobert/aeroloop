import asyncio
import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from aeroloop_subnet import forward_round as fr
from aeroloop_subnet.miner import create_app


def measured_rows(start: datetime, hours: int, bias: float = 1.5):
    rows = []
    for index in range(hours):
        ts = start + timedelta(hours=index)
        subject = 10.0 + (index % 5)
        timestamp = ts.isoformat()
        rows.append({
            "station_id": "sc:1",
            "timestamp": timestamp,
            "inputs": {
                "pm25_subject": subject,
                "humidity": 50.0,
                "wind_speed": 5.0,
                "precipitation": 0.0,
                "timestamp": timestamp,
            },
            "actual": subject + bias,
        })
    return rows


def timing():
    return {
        "tune_start": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "tune_end": datetime(2026, 1, 1, 11, tzinfo=timezone.utc),
        "response_deadline": datetime(2099, 1, 1, tzinfo=timezone.utc),
        "holdout_start": datetime(2099, 1, 2, tzinfo=timezone.utc),
        "holdout_end": datetime(2099, 1, 2, 23, tzinfo=timezone.utc),
    }


async def open_fixture_round(tmp_path, monkeypatch):
    rows = measured_rows(datetime(2026, 1, 1, tzinfo=timezone.utc), 12)

    async def fake_fetch(*args, **kwargs):
        return rows

    monkeypatch.setattr(fr, "fetch_pair_rows", fake_fetch)
    t = timing()
    return await fr.open_round(
        tmp_path,
        round_id="forward-test-round",
        subject_uid="sc:1",
        reference_station="NLTEST",
        tune_start=t["tune_start"],
        tune_end=t["tune_end"],
        response_deadline=t["response_deadline"],
        holdout_start=t["holdout_start"],
        holdout_end=t["holdout_end"],
    )


def test_fetch_pair_rows_intersects_hourly_measurement_series(monkeypatch):
    def fake_sensor_history(sensor_id, sensor_type, start, end):
        return [
            {"uid": "sc:1", "timestamp": "2026-01-01 00:00:00", "species": "PM25", "value": 10.0, "flags": {}},
            {"uid": "sc:1", "timestamp": "2026-01-01 01:00:00", "species": "PM25", "value": 11.0, "flags": {}},
            {"uid": "sc:1", "timestamp": "2026-01-01 02:00:00", "species": "PM25", "value": 12.0, "flags": {}},
        ]

    async def fake_reference(number, formula, start, end, client=None):
        return {
            "2026-01-01 00:00:00": 11.5,
            "2026-01-01 02:00:00": 13.5,
        }

    monkeypatch.setattr(fr.sc, "fetch_sensor_history", fake_sensor_history)
    monkeypatch.setattr(fr.lm, "fetch_measurements", fake_reference)

    rows = asyncio.run(fr.fetch_pair_rows(
        "sc:1", "sds011", "NLTEST", "PM25",
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 1, 1, 2, tzinfo=timezone.utc),
    ))

    assert [row["timestamp"] for row in rows] == [
        "2026-01-01T00:00:00+00:00",
        "2026-01-01T02:00:00+00:00",
    ]
    assert rows[0]["inputs"]["pm25_subject"] == 10.0
    assert rows[0]["actual"] == 11.5
    assert rows[0]["inputs"]["weather_fields_note"].startswith("neutral placeholders")


def test_fetch_pair_rows_uses_pm10_subject_key_for_pm10_rounds(monkeypatch):
    def fake_sensor_history(sensor_id, sensor_type, start, end):
        return [
            {"uid": "sc:1", "timestamp": "2026-01-01 00:00:00", "species": "PM10", "value": 30.0, "flags": {}},
        ]

    async def fake_reference(number, formula, start, end, client=None):
        assert formula == "PM10"
        return {"2026-01-01 00:00:00": 33.0}

    monkeypatch.setattr(fr.sc, "fetch_sensor_history", fake_sensor_history)
    monkeypatch.setattr(fr.lm, "fetch_measurements", fake_reference)

    rows = asyncio.run(fr.fetch_pair_rows(
        "sc:1", "sds011", "NLTEST", "PM10",
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    ))

    assert rows[0]["inputs"]["pm10_subject"] == 30.0
    assert "pm25_subject" not in rows[0]["inputs"]
    assert rows[0]["actual"] == 33.0


def test_open_round_contains_only_pre_cutoff_tune_rows(tmp_path, monkeypatch):
    state = asyncio.run(open_fixture_round(tmp_path, monkeypatch))

    assert state["status"] == "open"
    assert state["challenge"]["challenge_id"] == "forward-test-round"
    assert len(state["challenge"]["tune"]) == 12
    assert state["challenge"]["tune_cutoff"] == "2026-01-01T11:00:00+00:00"
    assert max(row["timestamp"] for row in state["challenge"]["tune"]) == "2026-01-01T11:00:00+00:00"
    assert state["tune_source"]["row_count"] == 12


def test_open_round_refuses_to_overwrite_existing_round_evidence(tmp_path, monkeypatch):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))

    with pytest.raises(ValueError, match="rather than overwriting evidence"):
        asyncio.run(open_fixture_round(tmp_path, monkeypatch))


def test_collect_responses_freezes_pretruth_file_before_future_window(tmp_path, monkeypatch):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))
    transport = httpx.ASGITransport(app=create_app())
    miners = [
        {"id": "first", "url": "http://miner", "uid": 1, "operator": "op-one"},
        {"id": "copycat", "url": "http://miner", "uid": 2, "operator": "op-two"},
    ]

    state = fr.collect_responses(
        tmp_path,
        miners,
        transport=transport,
        now=datetime(2098, 12, 31, tzinfo=timezone.utc),
    )

    pretruth_path = tmp_path / "pretruth.json"
    assert state["status"] == "responses_collected"
    assert pretruth_path.exists()
    assert state["pretruth"]["sha256"] == fr.sha256_file(pretruth_path)
    doc = json.loads(pretruth_path.read_text())
    assert doc["kind"] == fr.PRETRUTH_KIND
    assert len(doc["responses"]) == 2
    assert all(row["status"] == "response" for row in doc["responses"])
    assert all(row["admissible_before_deadline"] for row in doc["responses"])
    assert all(len(row["response_sha256"]) == 64 for row in doc["responses"])
    assert doc["timing"]["holdout_start"] == "2099-01-02T00:00:00+00:00"
    assert [row["operator"] for row in doc["miners"]] == ["op-one", "op-two"]


def test_collect_refuses_late_response_collection(tmp_path, monkeypatch):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))
    with pytest.raises(ValueError, match="response deadline"):
        fr.collect_responses(
            tmp_path,
            [{"id": "first", "url": "http://miner"}],
            now=datetime(2099, 1, 1, tzinfo=timezone.utc),
        )


def test_score_round_reveals_future_holdout_and_marks_commit_before_truth(tmp_path, monkeypatch):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))
    transport = httpx.ASGITransport(app=create_app())
    fr.collect_responses(
        tmp_path,
        [{"id": "first", "url": "http://miner", "uid": 1}],
        transport=transport,
        now=datetime(2098, 12, 31, tzinfo=timezone.utc),
    )

    holdout_rows = measured_rows(datetime(2099, 1, 2, tzinfo=timezone.utc), 24)

    async def fake_holdout(*args, **kwargs):
        return holdout_rows

    monkeypatch.setattr(fr, "fetch_pair_rows", fake_holdout)
    evidence = fr.score_round(
        tmp_path,
        now=datetime(2099, 1, 4, tzinfo=timezone.utc),
    )

    assert evidence["forward_round"]["commit_before_truth"] is True
    assert evidence["forward_round"]["pretruth"]["sha256"] == fr.sha256_file(tmp_path / "pretruth.json")
    assert evidence["challenge"]["holdout_n"] == 24
    assert evidence["weights"]["first"] == 1.0
    assert not any("public historical fixture" in note for note in evidence["integrity_notes"])
    assert any("frozen in pretruth.json" in note for note in evidence["integrity_notes"])
    assert (tmp_path / "score.json").exists()
    assert fr.load_round(tmp_path)["status"] == "scored"


def test_anchor_pretruth_publishes_and_records_channel_commitment(tmp_path, monkeypatch):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))
    transport = httpx.ASGITransport(app=create_app())
    fr.collect_responses(
        tmp_path,
        [{"id": "first", "url": "http://miner", "uid": 1}],
        transport=transport,
        now=datetime(2098, 12, 31, tzinfo=timezone.utc),
    )
    digest = fr.sha256_file(tmp_path / "pretruth.json")
    committed = False
    tx_calls = []

    def fake_btcli(argv, timeout_s=fr.BTCLI_TIMEOUT_S):
        nonlocal committed
        if "set-channel-commitment" in argv:
            tx_calls.append(argv)
            if "--dry-run" in argv:
                return {"ok": True, "violations": [], "fee_tao": 0.001}
            committed = True
            return {"success": True, "extrinsic_id": "123-0001", "block_hash": "0xabc", "fee_tao": 0.001}
        if "channel-commitment" in argv:
            return {
                "block": 123,
                "data": "0x" + digest if committed else None,
                "fields": [],
                "revealed": [],
            }
        if "block-info" in argv:
            return {
                "number": 123,
                "hash": "0xabc",
                "timestamp": "2098-12-31T23:00:00+00:00",
                "extrinsics": ["Commitments.set_commitment_to"],
            }
        raise AssertionError(f"unexpected btcli argv: {argv}")

    monkeypatch.setattr(fr, "_default_btcli_bin", lambda: "/tmp/btcli")
    monkeypatch.setattr(fr, "_run_btcli_json", fake_btcli)

    artifact = fr.anchor_pretruth_to_channel(tmp_path, netuid=778, hotkey_ss58="validator-hotkey")

    assert artifact["status"] == "submitted"
    assert artifact["readback_matches_pretruth_sha256"] is True
    assert artifact["timing_proof"]["before_response_deadline"] is True
    assert artifact["timing_proof"]["before_holdout_start"] is True
    assert len(tx_calls) == 2  # dry-run plus submission
    assert (tmp_path / "chain-anchor.json").exists()
    state = fr.load_round(tmp_path)
    commitment = state["pretruth"]["bittensor_channel_commitment"]
    assert commitment["extrinsic_id"] == "123-0001"
    assert commitment["chain_timestamp"] == "2098-12-31T23:00:00+00:00"
    assert commitment["before_response_deadline"] is True
    assert commitment["before_holdout_start"] is True


def test_chain_axon_validation_matches_configured_urls_to_neuron_metadata(monkeypatch):
    neurons = [
        {
            "uid": 1,
            "hotkey": "miner-a-hotkey",
            "raw": {"axon_info": {"ip": 2302805856, "port": 8918, "block": 100}},
        },
        {
            "uid": 2,
            "hotkey": "miner-b-hotkey",
            "raw": {"axon_info": {"ip": 2302805856, "port": 8919, "block": 101}},
        },
    ]
    monkeypatch.setattr(fr, "_default_btcli_bin", lambda: "/tmp/btcli")
    monkeypatch.setattr(fr, "_run_btcli_json", lambda argv, timeout_s=fr.BTCLI_TIMEOUT_S: neurons)
    miners = [
        {"id": "miner-a", "uid": 1, "hotkey": "miner-a-hotkey", "url": "http://137.66.7.96:8918"},
        {"id": "miner-b", "uid": 2, "hotkey": "miner-b-hotkey", "url": "http://137.66.7.96:8919"},
    ]

    validation = fr.validate_miners_match_chain_axons(miners, netuid=778)

    assert [row["matches_chain_axon"] for row in validation["rows"]] == [True, True]
    assert validation["rows"][0]["chain_axon"] == "137.66.7.96:8918"

    miners[1]["url"] = "http://4.tcp.eu.ngrok.io:28743"
    with pytest.raises(ValueError, match="does not match chain axon"):
        fr.validate_miners_match_chain_axons(miners, netuid=778)


def test_build_forward_challenge_rejects_mixed_species_subject_keys():
    rows = measured_rows(datetime(2026, 1, 1, tzinfo=timezone.utc), 6)
    rows[0]["inputs"]["pm10_subject"] = 99.0

    try:
        fr.build_forward_challenge(
            rows,
            round_id="mixed",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            species="PM25",
            subject_uid="sc:1",
            reference_station="NLTEST",
        )
    except ValueError as exc:
        assert "must not mix" in str(exc)
    else:
        raise AssertionError("mixed species subject keys should be rejected")


def test_fetch_pair_rows_can_align_real_open_meteo_weather(monkeypatch):
    def fake_sensor_history(sensor_id, sensor_type, start, end):
        return [
            {"uid": "sc:1", "timestamp": "2026-01-01 00:00:00", "species": "PM25", "value": 10.0, "flags": {}},
            {"uid": "sc:1", "timestamp": "2026-01-01 01:00:00", "species": "PM25", "value": 11.0, "flags": {}},
        ]

    async def fake_reference(number, formula, start, end, client=None):
        return {
            "2026-01-01 00:00:00": 11.5,
            "2026-01-01 01:00:00": 12.5,
        }

    async def fake_station(number, client=None):
        return {"code": number, "lat": 52.1, "lon": 5.1}

    async def fake_weather(lat, lon, start, end, client=None):
        assert (lat, lon) == (52.1, 5.1)
        return {
            "2026-01-01T00:00:00+00:00": {"humidity": 81.0, "wind_speed": 4.2, "precipitation": 0.1},
        }

    monkeypatch.setattr(fr.sc, "fetch_sensor_history", fake_sensor_history)
    monkeypatch.setattr(fr.lm, "fetch_measurements", fake_reference)
    monkeypatch.setattr(fr.lm, "fetch_station", fake_station)
    monkeypatch.setattr(fr, "fetch_open_meteo_archive", fake_weather)

    rows = asyncio.run(fr.fetch_pair_rows(
        "sc:1", "sds011", "NLTEST", "PM25",
        datetime(2026, 1, 1, tzinfo=timezone.utc),
        datetime(2026, 1, 1, 1, tzinfo=timezone.utc),
        include_weather=True,
    ))

    assert len(rows) == 1  # the incomplete weather hour is excluded rather than imputed
    assert rows[0]["inputs"]["humidity"] == 81.0
    assert rows[0]["inputs"]["wind_speed"] == 4.2
    assert rows[0]["inputs"]["precipitation"] == 0.1
    assert rows[0]["inputs"]["weather_source"] == "Open-Meteo historical archive"
    assert "Open-Meteo" in rows[0]["inputs"]["weather_fields_note"]


def test_holdout_fetch_preserves_round_weather_mode(monkeypatch):
    seen = []

    async def fake_fetch(*args, **kwargs):
        seen.append(kwargs.get("include_weather"))
        return []

    monkeypatch.setattr(fr, "fetch_pair_rows", fake_fetch)
    state = {
        "subject": {"uid": "sc:1", "type": "sds011"},
        "reference": {"station": "NLTEST"},
        "species": "PM25",
        "weather": {"mode": "open-meteo-reference-coordinates"},
        "timing": {
            "holdout_start": "2099-01-02T00:00:00+00:00",
            "holdout_end": "2099-01-02T23:00:00+00:00",
        },
    }

    asyncio.run(fr._fetch_holdout_for_state(state))

    assert seen == [True]


def test_anchor_pretruth_records_commitment_when_block_info_readback_is_transiently_unavailable(
    tmp_path, monkeypatch
):
    asyncio.run(open_fixture_round(tmp_path, monkeypatch))
    transport = httpx.ASGITransport(app=create_app())
    fr.collect_responses(
        tmp_path,
        [{"id": "first", "url": "http://miner", "uid": 1}],
        transport=transport,
        now=datetime(2098, 12, 31, tzinfo=timezone.utc),
    )
    digest = fr.sha256_file(tmp_path / "pretruth.json")
    committed = False

    def fake_btcli(argv, timeout_s=fr.BTCLI_TIMEOUT_S):
        nonlocal committed
        if "set-channel-commitment" in argv:
            if "--dry-run" in argv:
                return {"ok": True, "violations": [], "fee_tao": 0.001}
            committed = True
            return {"success": True, "extrinsic_id": "123-0001", "block_hash": "0xabc", "fee_tao": 0.001}
        if "channel-commitment" in argv:
            return {"block": 123, "data": "0x" + digest if committed else None, "fields": [], "revealed": []}
        if "block-info" in argv:
            raise RuntimeError("btcli failed (1): websocket handshake timed out")
        raise AssertionError(f"unexpected btcli argv: {argv}")

    monkeypatch.setattr(fr, "_default_btcli_bin", lambda: "/tmp/btcli")
    monkeypatch.setattr(fr, "_run_btcli_json", fake_btcli)

    artifact = fr.anchor_pretruth_to_channel(tmp_path, netuid=778, hotkey_ss58="validator-hotkey")

    assert artifact["status"] == "submitted"
    assert artifact["readback_matches_pretruth_sha256"] is True
    assert artifact["block_info"] is None
    assert "websocket handshake" in artifact["block_info_error"]
    assert artifact["timing_proof"] == {}
    assert (tmp_path / "chain-anchor.json").exists()
