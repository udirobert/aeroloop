"""Two-phase forward-looking real measurement rounds.

Unlike the frozen historical fixture, this runner separates response collection
from truth collection in time. The validator opens a round using only published
pre-cutoff data, collects signed miner responses before the future scoring
window starts, writes a pre-truth evidence bundle, then scores that frozen
response set after the reference/sensor archives become available.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import ipaddress
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx

from sensors import luchtmeetnet as lm
from sensors import sensor_community as sc

from .chain import set_weights_from_evidence, weights_by_uid
from .chain_round import _exception_fields, _extrinsic_fields, _uid_map
from .client import query_miners
from .protocol import (
    PROTOCOL_VERSION,
    CorrectionChallenge,
    CorrectionExample,
    CorrectionResponse,
    canonical_json,
    commitment_hash,
)
from .real_fixture import IDENTITY_INCUMBENT_PARAMS
from .validator import evaluate_round
from .validator_runner import header_factories_from_wallet, load_miner_config, write_evidence

ROUND_KIND = "aeroloop-subnet-forward-round-v1"
PRETRUTH_KIND = "aeroloop-subnet-forward-round-pretruth-v1"
CHAIN_ANCHOR_KIND = "aeroloop-forward-round-bittensor-channel-commitment-v1"
DEFAULT_SUBJECT_UID = "sc:89661"
DEFAULT_SUBJECT_TYPE = "sds011"
DEFAULT_REFERENCE_STATION = "NL49680"
DEFAULT_VALIDATOR_HOTKEY_SS58 = "5FemRHv79EJd2LbmEA7ctNuumyqrvejdKhR9E8UmxrNDy4NT"
MIN_HOLDOUT_ROWS = 6
MIN_WINDOW_COVERAGE = 0.75
OTS_TIMEOUT_S = 60
BTCLI_TIMEOUT_S = 120
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_time(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"timestamp must include a timezone: {value}")
    return dt.astimezone(timezone.utc)


def source_hour_to_iso(value: str) -> str:
    return parse_time(value.replace(" ", "T") + "+00:00").isoformat()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_hours(start: datetime, end: datetime) -> int:
    return int((end - start).total_seconds() // 3600) + 1


def window_coverage(rows: List[Dict[str, Any]], start: datetime, end: datetime) -> float:
    return len(rows) / max(1, expected_hours(start, end))


async def fetch_open_meteo_archive(
    lat: float,
    lon: float,
    start: datetime,
    end: datetime,
    client: Optional[httpx.AsyncClient] = None,
) -> Dict[str, Dict[str, float]]:
    """Hourly historical weather keyed by UTC hour ISO timestamp.

    Open-Meteo archive values are observational/reanalysis weather inputs, not
    air-quality measurements. They are used only as correction covariates.
    """
    own = client is None
    client = client or httpx.AsyncClient(timeout=60)
    try:
        response = await client.get(OPEN_METEO_ARCHIVE_URL, params={
            "latitude": lat,
            "longitude": lon,
            "hourly": "relative_humidity_2m,wind_speed_10m,precipitation",
            "timezone": "UTC",
            "start_date": start.date().isoformat(),
            "end_date": end.date().isoformat(),
        })
        response.raise_for_status()
        hourly = response.json().get("hourly") or {}
    finally:
        if own:
            await client.aclose()

    times = hourly.get("time") or []
    humidity = hourly.get("relative_humidity_2m") or []
    wind = hourly.get("wind_speed_10m") or []
    precipitation = hourly.get("precipitation") or []
    rows: Dict[str, Dict[str, float]] = {}
    for index, raw_time in enumerate(times):
        try:
            values = {
                "humidity": float(humidity[index]),
                "wind_speed": float(wind[index]),
                "precipitation": float(precipitation[index]),
            }
        except (IndexError, TypeError, ValueError):
            continue
        timestamp = parse_time(raw_time + "+00:00").replace(minute=0, second=0, microsecond=0).isoformat()
        rows[timestamp] = values
    return rows


async def fetch_pair_rows(
    subject_uid: str,
    subject_type: str,
    reference_station: str,
    species: str,
    start: datetime,
    end: datetime,
    include_weather: bool = False,
) -> List[Dict[str, Any]]:
    """Fetch aligned hourly measured subject/reference rows for [start, end]."""
    if species not in {"PM25", "PM10"}:
        raise ValueError("forward rounds support PM25 and PM10")
    measurement_field = "pm25_subject" if species == "PM25" else "pm10_subject"
    sensor_id = int(subject_uid.split(":", 1)[1])
    sensor_rows = await asyncio.to_thread(
        sc.fetch_sensor_history,
        sensor_id,
        subject_type,
        start,
        end,
    )
    reference = await lm.fetch_measurements(reference_station, species, start, end)
    weather: Dict[str, Dict[str, float]] = {}
    weather_metadata: Dict[str, Any] = {}
    if include_weather:
        station = await lm.fetch_station(reference_station)
        if station.get("lat") is None or station.get("lon") is None:
            raise ValueError(f"reference station {reference_station} has no coordinates for weather lookup")
        weather = await fetch_open_meteo_archive(station["lat"], station["lon"], start, end)
        weather_metadata = {
            "weather_source": "Open-Meteo historical archive",
            "weather_location": "RIVM reference station coordinates",
            "weather_latitude": station["lat"],
            "weather_longitude": station["lon"],
        }
    subject = {
        source_hour_to_iso(row["timestamp"]): row["value"]
        for row in sensor_rows
        if row.get("species") == species
    }
    reference_iso = {source_hour_to_iso(key): value for key, value in reference.items()}
    rows: List[Dict[str, Any]] = []
    for timestamp in sorted(set(subject) & set(reference_iso)):
        if include_weather:
            weather_values = weather.get(timestamp)
            if weather_values is None:
                continue
            weather_inputs = dict(weather_values)
            weather_note = "hourly Open-Meteo archive values at the reference-station coordinates"
        else:
            weather_inputs = {"humidity": 50.0, "wind_speed": 5.0, "precipitation": 0.0}
            weather_note = "neutral placeholders; aligned weather is not part of this audit fixture"
        rows.append({
            "station_id": subject_uid,
            "timestamp": timestamp,
            "inputs": {
                measurement_field: subject[timestamp],
                **weather_inputs,
                "reference_station": reference_station,
                "subject_source": "archive.sensor.community",
                "subject_type": "low-cost sensor hourly mean",
                **weather_metadata,
                "timestamp": timestamp,
                "weather_fields_note": weather_note,
            },
            "actual": reference_iso[timestamp],
        })
    return rows


def build_forward_challenge(
    rows: List[Dict[str, Any]],
    *,
    round_id: str,
    created_at: datetime,
    species: str,
    subject_uid: str,
    reference_station: str,
) -> CorrectionChallenge:
    if len(rows) < 6:
        raise ValueError(f"need at least 6 aligned tune rows, got {len(rows)}")
    measurement_field = "pm25_subject" if species == "PM25" else "pm10_subject"
    wrong_field = "pm10_subject" if species == "PM25" else "pm25_subject"
    for row in rows:
        inputs = row.get("inputs") or {}
        if measurement_field not in inputs:
            raise ValueError(f"{species} forward rows must contain {measurement_field}")
        if wrong_field in inputs:
            raise ValueError(f"{species} forward rows must not mix in {wrong_field}")
    return CorrectionChallenge(
        protocol_version=PROTOCOL_VERSION,
        challenge_id=round_id,
        created_at=iso(created_at),
        species=species,
        synthetic=False,
        data_source=(
            f"forward-looking sensor.community {subject_uid} vs RIVM {reference_station}; "
            "tune rows were published before round opening; scoring rows are collected only after miner responses"
        ),
        tune_cutoff=rows[-1]["timestamp"],
        incumbent_version="identity-raw-sensor-v0",
        incumbent_params=dict(IDENTITY_INCUMBENT_PARAMS),
        tune=[CorrectionExample.model_validate(row) for row in rows],
    )


def _write_json(path: Path, document: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")


def _read_json(path: Path) -> Dict[str, Any]:
    doc = json.loads(path.read_text())
    if not isinstance(doc, dict):
        raise ValueError(f"expected JSON object in {path}")
    return doc


def round_state_path(round_dir: str | Path) -> Path:
    return Path(round_dir) / "round.json"


def pretruth_path(round_dir: str | Path) -> Path:
    return Path(round_dir) / "pretruth.json"


def score_path(round_dir: str | Path) -> Path:
    return Path(round_dir) / "score.json"


def chain_anchor_path(round_dir: str | Path) -> Path:
    return Path(round_dir) / "chain-anchor.json"


def load_round(round_dir: str | Path) -> Dict[str, Any]:
    state = _read_json(round_state_path(round_dir))
    if state.get("kind") != ROUND_KIND:
        raise ValueError(f"unexpected round kind in {round_state_path(round_dir)}")
    return state


def save_round(round_dir: str | Path, state: Dict[str, Any]) -> None:
    _write_json(round_state_path(round_dir), state)


async def open_round(
    round_dir: str | Path,
    *,
    round_id: Optional[str] = None,
    subject_uid: str = DEFAULT_SUBJECT_UID,
    subject_type: str = DEFAULT_SUBJECT_TYPE,
    reference_station: str = DEFAULT_REFERENCE_STATION,
    species: str = "PM25",
    tune_start: datetime,
    tune_end: datetime,
    response_deadline: datetime,
    holdout_start: datetime,
    holdout_end: datetime,
    real_weather: bool = False,
) -> Dict[str, Any]:
    if round_state_path(round_dir).exists():
        raise ValueError(
            "round directory already contains round.json; choose a new round directory rather than overwriting evidence"
        )
    if not response_deadline < holdout_start < holdout_end:
        raise ValueError("require response_deadline < holdout_start < holdout_end")
    if not tune_start <= tune_end < response_deadline:
        raise ValueError("require tune_start <= tune_end < response_deadline")
    rows = await fetch_pair_rows(
        subject_uid, subject_type, reference_station, species, tune_start, tune_end,
        include_weather=real_weather,
    )
    coverage = window_coverage(rows, tune_start, tune_end)
    if coverage < MIN_WINDOW_COVERAGE:
        raise ValueError(
            f"tune window coverage {coverage:.2%} is below required {MIN_WINDOW_COVERAGE:.0%}; "
            "choose a better-covered window rather than silently scoring sparse data"
        )
    created = utcnow()
    round_id = round_id or (
        f"fw-{subject_uid.replace(':', '')}-{reference_station.lower()}-{species.lower()}-"
        f"{holdout_start.date().isoformat()}_{holdout_end.date().isoformat()}"
    )
    challenge = build_forward_challenge(
        rows,
        round_id=round_id,
        created_at=created,
        species=species,
        subject_uid=subject_uid,
        reference_station=reference_station,
    )
    tune_canonical = canonical_json(rows)
    state = {
        "kind": ROUND_KIND,
        "status": "open",
        "round_id": round_id,
        "created_at": iso(created),
        "species": species,
        "synthetic": False,
        "subject": {
            "uid": subject_uid,
            "type": subject_type,
            "source": "sensor.community archive CSV hourly means",
        },
        "reference": {
            "station": reference_station,
            "source": "RIVM Luchtmeetnet open API hourly measurements",
        },
        "timing": {
            "tune_start": iso(tune_start),
            "tune_end": iso(tune_end),
            "response_deadline": iso(response_deadline),
            "holdout_start": iso(holdout_start),
            "holdout_end": iso(holdout_end),
        },
        "challenge": challenge.model_dump(mode="json"),
        "tune_source": {
            "row_count": len(rows),
            "expected_hours": expected_hours(tune_start, tune_end),
            "coverage": round(coverage, 6),
            "first_timestamp": rows[0]["timestamp"],
            "last_timestamp": rows[-1]["timestamp"],
            "sha256": sha256_text(tune_canonical),
        },
        "weather": {
            "mode": "open-meteo-reference-coordinates" if real_weather else "neutral-placeholder",
            "note": (
                "hourly Open-Meteo archive covariates at reference-station coordinates"
                if real_weather
                else "neutral placeholders; subject and actual values are measurement series"
            ),
        },
        "integrity_notes": [
            "the challenge sent to miners contains only pre-cutoff tune rows",
            "the future scoring window and response deadline are fixed before response collection",
            "miner responses must be collected before both the response deadline and the start of the scoring window",
            (
                "weather fields are Open-Meteo archive covariates at reference-station coordinates; "
                "subject and actual values are measurement series"
                if real_weather
                else "weather fields are neutral placeholders; subject and actual values are measurement series"
            ),
        ],
    }
    save_round(round_dir, state)
    return state


def _default_ots_bin() -> Optional[str]:
    if os.getenv("OTS_BIN"):
        return os.getenv("OTS_BIN")
    found = shutil.which("ots")
    if found:
        return found
    local = Path(__file__).resolve().parents[1] / ".venv" / "bin" / "ots"
    return str(local) if local.exists() else None


def stamp_pretruth_file(path: Path, timeout_s: int = OTS_TIMEOUT_S) -> Dict[str, Any]:
    """Best-effort OpenTimestamps stamp of the immutable pre-truth bundle."""
    binary = _default_ots_bin()
    if not binary:
        return {"status": "unavailable"}
    env = dict(os.environ)
    if "SSL_CERT_FILE" not in env:
        try:
            import certifi

            env["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass
    try:
        result = subprocess.run(
            [binary, "stamp", str(path)],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"status": "error", "error": "ots stamp timed out"}
    ots_file = Path(str(path) + ".ots")
    if result.returncode != 0 or not ots_file.exists():
        return {"status": "error", "error": (result.stderr or result.stdout).strip()[:300]}
    return {
        "status": "pending",
        "ots_file": str(ots_file),
        "output": (result.stdout or result.stderr).strip()[:300],
    }


def _default_btcli_bin() -> Optional[str]:
    if os.getenv("BTCLI_BIN"):
        return os.getenv("BTCLI_BIN")
    found = shutil.which("btcli")
    if found:
        return found
    local = Path(__file__).resolve().parents[1] / ".venv-subnet" / "bin" / "btcli"
    return str(local) if local.exists() else None


def _run_btcli_json(argv: List[str], timeout_s: int = BTCLI_TIMEOUT_S) -> Any:
    try:
        result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"btcli timed out: {' '.join(argv[:8])}") from exc
    if result.returncode != 0:
        raise RuntimeError(f"btcli failed ({result.returncode}): {(result.stderr or result.stdout).strip()[:500]}")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"btcli did not emit JSON: {result.stdout[:300]}") from exc
    return {} if document is None else document


def _btcli_base(
    binary: str,
    *,
    network: str,
    wallet: str,
    validator_hotkey: str,
    wallet_path: str,
) -> List[str]:
    return [
        binary,
        "--network", network,
        "--wallet", wallet,
        "--wallet-hotkey", validator_hotkey,
        "--wallet-path", str(Path(wallet_path).expanduser()),
        "--json",
    ]


def _commitment_hex(document: Dict[str, Any]) -> str:
    return str(document.get("data") or "").lower().removeprefix("0x")


def validate_miners_match_chain_axons(
    miners: List[Dict[str, Any]],
    *,
    netuid: int,
    network: str = "test",
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    wallet_path: str = "~/.bittensor/wallets",
) -> Dict[str, Any]:
    """Require configured miner URLs to match their current chain axon metadata."""
    binary = _default_btcli_bin()
    if not binary:
        raise ValueError("btcli is unavailable; install the subnet environment or set BTCLI_BIN")
    base = _btcli_base(
        binary,
        network=network,
        wallet=wallet,
        validator_hotkey=validator_hotkey,
        wallet_path=wallet_path,
    )
    neurons = _run_btcli_json(base + ["query", "neurons", "--netuid", str(netuid)])
    if not isinstance(neurons, list):
        raise RuntimeError("btcli query neurons did not return a list")
    by_uid = {int(neuron["uid"]): neuron for neuron in neurons if neuron.get("uid") is not None}

    rows: List[Dict[str, Any]] = []
    errors: List[str] = []
    for miner in miners:
        miner_id = miner["id"]
        uid = miner.get("uid")
        neuron = by_uid.get(int(uid)) if uid is not None else None
        if neuron is None:
            errors.append(f"{miner_id}: no chain neuron for uid {uid}")
            continue
        if miner.get("hotkey") != neuron.get("hotkey"):
            errors.append(f"{miner_id}: configured hotkey does not match chain uid {uid}")
            continue
        axon = (neuron.get("raw") or {}).get("axon_info") or {}
        try:
            expected_host = str(ipaddress.IPv4Address(int(axon.get("ip") or 0)))
            expected_port = int(axon.get("port") or 0)
        except (TypeError, ValueError):
            errors.append(f"{miner_id}: undecodable chain axon metadata")
            continue
        parsed = urlparse(miner["url"])
        actual_port = parsed.port
        matches = parsed.hostname == expected_host and actual_port == expected_port
        row = {
            "miner_id": miner_id,
            "uid": int(uid),
            "hotkey": neuron.get("hotkey"),
            "configured_url": miner["url"],
            "chain_axon": f"{expected_host}:{expected_port}",
            "axon_block": axon.get("block"),
            "matches_chain_axon": matches,
        }
        rows.append(row)
        if not matches:
            errors.append(
                f"{miner_id}: configured URL {miner['url']} does not match chain axon {expected_host}:{expected_port}"
            )
    if errors:
        raise ValueError("miner endpoint chain-axon validation failed: " + "; ".join(errors))
    return {
        "netuid": netuid,
        "network": network,
        "checked_at": iso(utcnow()),
        "rows": rows,
    }


def anchor_pretruth_to_channel(
    round_dir: str | Path,
    *,
    netuid: int,
    hotkey_ss58: str = DEFAULT_VALIDATOR_HOTKEY_SS58,
    mechid: int = 0,
    channel: int = 0,
    network: str = "test",
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    wallet_path: str = "~/.bittensor/wallets",
    max_burn_tao: str = "0",
    submit: bool = True,
) -> Dict[str, Any]:
    """Publish or verify the pretruth SHA-256 as a subnet channel commitment."""
    state = load_round(round_dir)
    if state["status"] not in {"responses_collected", "scored"}:
        raise ValueError(f"cannot anchor round in status {state['status']}")
    pretruth = state.get("pretruth") or {}
    path = pretruth_path(round_dir)
    digest = sha256_file(path)
    if digest != pretruth.get("sha256"):
        raise ValueError("pretruth.json hash differs from round.json; refusing to anchor ambiguous evidence")
    binary = _default_btcli_bin()
    if not binary:
        raise ValueError("btcli is unavailable; install the subnet environment or set BTCLI_BIN")

    base = _btcli_base(
        binary,
        network=network,
        wallet=wallet,
        validator_hotkey=validator_hotkey,
        wallet_path=wallet_path,
    )
    query_args = base + [
        "query", "channel-commitment",
        "--netuid", str(netuid),
        "--mechid", str(mechid),
        "--channel", str(channel),
        "--hotkey", hotkey_ss58,
    ]
    readback = _run_btcli_json(query_args)
    already_present = _commitment_hex(readback) == digest
    dry_run: Optional[Dict[str, Any]] = None
    submit_result: Optional[Dict[str, Any]] = None

    if not already_present:
        tx_args = base + [
            "tx", "set-channel-commitment",
            "--netuid", str(netuid),
            "--mechid", str(mechid),
            "--channel", str(channel),
            "--data", digest,
            "--encoding", "hex",
            "--max-burn-tao", max_burn_tao,
            "--yes",
        ]
        dry_run = _run_btcli_json(tx_args + ["--dry-run"])
        if not dry_run.get("ok") or dry_run.get("violations"):
            raise RuntimeError(f"channel commitment dry-run rejected the transaction: {dry_run.get('violations')}")
        if submit:
            submit_result = _run_btcli_json(tx_args)
            if not submit_result.get("success"):
                raise RuntimeError(f"channel commitment transaction failed: {submit_result}")
            readback = _run_btcli_json(query_args)

    out = chain_anchor_path(round_dir)
    previous: Dict[str, Any] = {}
    if out.exists():
        try:
            previous = _read_json(out)
        except (OSError, json.JSONDecodeError, ValueError):
            previous = {}
    if submit_result is None and isinstance(previous.get("submit_result"), dict):
        submit_result = previous["submit_result"]

    matches = _commitment_hex(readback) == digest
    block_info: Optional[Dict[str, Any]] = None
    block_info_error: Optional[str] = None
    if matches and readback.get("block") is not None:
        try:
            block_info = _run_btcli_json(base + ["query", "block-info", "--block", str(readback["block"])])
        except RuntimeError as exc:
            block_info_error = str(exc)
            if isinstance(previous.get("block_info"), dict):
                block_info = previous["block_info"]
    elif isinstance(previous.get("block_info"), dict):
        block_info = previous["block_info"]

    timing = state["timing"]
    timing_proof: Dict[str, Any] = {}
    chain_timestamp = (block_info or {}).get("timestamp")
    if chain_timestamp:
        chain_time = parse_time(chain_timestamp)
        timing_proof = {
            "chain_timestamp": chain_timestamp,
            "response_deadline": timing["response_deadline"],
            "holdout_start": timing["holdout_start"],
            "before_response_deadline": chain_time < parse_time(timing["response_deadline"]),
            "before_holdout_start": chain_time < parse_time(timing["holdout_start"]),
        }

    if already_present:
        status = "already_present"
    elif submit_result:
        status = "submitted"
    else:
        status = "dry_run"
    artifact = {
        "kind": CHAIN_ANCHOR_KIND,
        "status": status,
        "round_id": state["round_id"],
        "pretruth_file": path.name,
        "pretruth_sha256": digest,
        "network": network,
        "netuid": netuid,
        "mechid": mechid,
        "channel": channel,
        "hotkey": hotkey_ss58,
        "dry_run": dry_run,
        "submit_result": submit_result,
        "readback": readback,
        "block_info": block_info,
        "block_info_error": block_info_error,
        "timing_proof": timing_proof,
        "readback_matches_pretruth_sha256": matches,
        "verification": {
            "query_command": (
                f"btcli --network {network} --json query channel-commitment --netuid {netuid} "
                f"--mechid {mechid} --channel {channel} --hotkey {hotkey_ss58}"
            ),
            "pretruth_sha256_command": f"shasum -a 256 {path}",
            "note": "the chain commitment is the raw SHA-256 bytes of pretruth.json, hex-encoded",
        },
    }
    if status == "dry_run":
        return artifact
    if not matches:
        raise RuntimeError("channel commitment readback does not match pretruth.json sha256")

    _write_json(out, artifact)
    state["pretruth"]["bittensor_channel_commitment"] = {
        "file": str(out),
        "network": network,
        "netuid": netuid,
        "mechid": mechid,
        "channel": channel,
        "hotkey": hotkey_ss58,
        "block": readback.get("block"),
        "extrinsic_id": (submit_result or {}).get("extrinsic_id"),
        "chain_timestamp": chain_timestamp,
        "before_response_deadline": timing_proof.get("before_response_deadline"),
        "before_holdout_start": timing_proof.get("before_holdout_start"),
        "readback_matches_pretruth_sha256": matches,
    }
    save_round(round_dir, state)
    return artifact


def collect_responses(
    round_dir: str | Path,
    miners: List[Dict[str, Any]],
    *,
    header_factories: Optional[Dict[str, Any]] = None,
    timeout: float = 10.0,
    use_ots: bool = False,
    transport: Optional[httpx.AsyncBaseTransport] = None,
    now: Optional[datetime] = None,
    verify_chain_axons: bool = False,
    netuid: Optional[int] = None,
    network: str = "test",
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    wallet_path: str = "~/.bittensor/wallets",
) -> Dict[str, Any]:
    """Collect and freeze miner responses before the future scoring window."""
    state = load_round(round_dir)
    if state["status"] == "responses_collected":
        raise ValueError("responses are already frozen; refusing to overwrite pre-truth evidence")
    if state["status"] != "open":
        raise ValueError(f"cannot collect responses for round in status {state['status']}")
    timing = state["timing"]
    now = now or utcnow()
    deadline = parse_time(timing["response_deadline"])
    holdout_start = parse_time(timing["holdout_start"])
    if now >= deadline:
        raise ValueError("response deadline has passed; open a new forward round rather than admitting late responses")
    if now >= holdout_start:
        raise ValueError("scoring window has started; responses would not be commit-before-truth")

    axon_validation = None
    if verify_chain_axons:
        if netuid is None:
            raise ValueError("netuid is required when verify_chain_axons is enabled")
        axon_validation = validate_miners_match_chain_axons(
            miners,
            netuid=netuid,
            network=network,
            wallet=wallet,
            validator_hotkey=validator_hotkey,
            wallet_path=wallet_path,
        )

    challenge = CorrectionChallenge.model_validate(state["challenge"])
    collection_started = utcnow()
    results = asyncio.run(query_miners(
        {miner["id"]: miner["url"] for miner in miners},
        challenge,
        timeout=timeout,
        transport=transport,
        header_factories=header_factories,
    ))
    collection_completed = utcnow()
    response_rows: List[Dict[str, Any]] = []
    for miner_id, response, latency_ms, completion_index in results:
        received_estimate = None
        admissible = False
        if latency_ms is not None:
            received = collection_started.timestamp() + latency_ms / 1000.0
            received_dt = datetime.fromtimestamp(received, tz=timezone.utc)
            received_estimate = iso(received_dt)
            admissible = received_dt < deadline and received_dt < holdout_start
        row = {
            "miner_id": miner_id,
            "latency_ms": latency_ms,
            "completion_index": completion_index,
            "received_at_estimate": received_estimate,
            "received_at_method": "collection_started_utc_plus_validator_measured_latency",
            "admissible_before_deadline": admissible,
        }
        if isinstance(response, CorrectionResponse):
            row.update({
                "status": "response",
                "response": response.model_dump(mode="json"),
                "response_sha256": commitment_hash(response),
                "commitment_sha256": response.commitment_sha256,
            })
        else:
            row.update({"status": "transport_error", "error": str(response)})
        response_rows.append(row)

    miner_meta = [
        {key: miner.get(key) for key in ("id", "url", "hotkey", "uid") if miner.get(key) is not None}
        for miner in miners
    ]
    document = {
        "kind": PRETRUTH_KIND,
        "round_id": state["round_id"],
        "status": "responses_collected",
        "collection_started_at": iso(collection_started),
        "collection_completed_at": iso(collection_completed),
        "species": state["species"],
        "synthetic": False,
        "subject": state["subject"],
        "reference": state["reference"],
        "timing": timing,
        "challenge": state["challenge"],
        "tune_source": state["tune_source"],
        "miners": miner_meta,
        "responses": response_rows,
        "integrity_notes": state["integrity_notes"] + [
            "this file is written before collection of the future scoring truth",
            (
                "response hashes commit to the semantic response payload; OpenTimestamps, when present, "
                "commits to this file's bytes"
            ),
        ],
    }
    if axon_validation is not None:
        document["chain_axon_validation"] = axon_validation
    path = pretruth_path(round_dir)
    _write_json(path, document)
    state.update({
        "status": "responses_collected",
        "miners": miner_meta,
        "pretruth": {
            "file": str(path),
            "sha256": sha256_file(path),
            "collection_completed_at": iso(collection_completed),
        },
    })
    if use_ots:
        state["pretruth"]["ots"] = stamp_pretruth_file(path)
    save_round(round_dir, state)
    return state


async def _fetch_holdout_for_state(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    timing = state["timing"]
    return await fetch_pair_rows(
        state["subject"]["uid"],
        state["subject"]["type"],
        state["reference"]["station"],
        state["species"],
        parse_time(timing["holdout_start"]),
        parse_time(timing["holdout_end"]),
        include_weather=(state.get("weather") or {}).get("mode") == "open-meteo-reference-coordinates",
    )


def _response_items(state: Dict[str, Any]) -> List[Tuple[Any, ...]]:
    items: List[Tuple[Any, ...]] = []
    for row in state.get("pretruth_responses", []):
        if row["status"] == "response" and row["admissible_before_deadline"]:
            response = CorrectionResponse.model_validate(row["response"])
        else:
            response = row.get("error") or "response missing or inadmissible before deadline"
        items.append((row["miner_id"], response, row.get("latency_ms"), row.get("completion_index", 0)))
    return items


async def score_round_async(
    round_dir: str | Path,
    *,
    set_weights: bool = False,
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    wallet_path: str = "~/.bittensor/wallets",
    netuid: Optional[int] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    state = load_round(round_dir)
    if state["status"] != "responses_collected":
        raise ValueError(f"cannot score round in status {state['status']}")
    timing = state["timing"]
    now = now or utcnow()
    if now <= parse_time(timing["holdout_end"]):
        raise ValueError("scoring window has not finished yet")

    pretruth_doc = _read_json(pretruth_path(round_dir))
    state["pretruth_responses"] = pretruth_doc["responses"]
    holdout = await _fetch_holdout_for_state(state)
    if len(holdout) < MIN_HOLDOUT_ROWS:
        raise ValueError(f"only {len(holdout)} aligned holdout rows available; retry after archive publication")
    holdout_start = parse_time(timing["holdout_start"])
    holdout_end = parse_time(timing["holdout_end"])
    holdout_coverage = window_coverage(holdout, holdout_start, holdout_end)
    if holdout_coverage < MIN_WINDOW_COVERAGE:
        raise ValueError(
            f"holdout window coverage {holdout_coverage:.2%} is below required {MIN_WINDOW_COVERAGE:.0%}; "
            "retry after archive publication or choose a better-covered window"
        )
    challenge = CorrectionChallenge.model_validate(state["challenge"])
    evidence = evaluate_round(challenge, _response_items(state), holdout)
    evidence["forward_round"] = {
        "kind": ROUND_KIND,
        "round_id": state["round_id"],
        "subject": state["subject"],
        "reference": state["reference"],
        "timing": timing,
        "pretruth": state["pretruth"],
        "holdout_source": {
            "row_count": len(holdout),
            "expected_hours": expected_hours(holdout_start, holdout_end),
            "coverage": round(holdout_coverage, 6),
            "retrieved_at": iso(now),
        },
        "commit_before_truth": True,
    }
    anchor = state.get("pretruth", {}).get("bittensor_channel_commitment") or {}
    anchor_note = (
        "the pretruth.json SHA-256 is published as a Bittensor channel commitment in "
        f"extrinsic {anchor.get('extrinsic_id')} at chain timestamp {anchor.get('chain_timestamp')}"
        if anchor.get("extrinsic_id")
        else "no Bittensor channel commitment is recorded for pretruth.json"
    )
    evidence["integrity_notes"] = [
        note for note in evidence["integrity_notes"]
        if "public historical fixture" not in note
    ] + [
        "miner responses were frozen in pretruth.json before the future scoring window started",
        "the scoring truth was collected only after the response deadline and scoring-window end",
        anchor_note,
        "OpenTimestamps proof is pending until the .ots receipt is upgraded and independently verified",
    ]

    if set_weights:
        if netuid is None:
            raise ValueError("--netuid is required when --set-weights is used")
        miners = state.get("miners") or []
        uid_map = _uid_map(miners)
        chain_evidence: Dict[str, Any] = {"netuid": netuid, "weights_submitted": False}
        try:
            chain_evidence["uid_weights"] = weights_by_uid(evidence, uid_map)
            result = set_weights_from_evidence(
                evidence,
                uid_map,
                netuid,
                wallet=wallet,
                hotkey=validator_hotkey,
                network="test",
            )
        except Exception as exc:
            chain_evidence["set_weights_exception"] = _exception_fields(exc)
        else:
            chain_evidence["weights_submitted"] = bool(getattr(result, "success", False))
            chain_evidence["set_weights_result"] = _extrinsic_fields(result)
        evidence["chain"] = chain_evidence

    out = score_path(round_dir)
    write_evidence(evidence, str(out))
    state["status"] = "scored"
    state["score"] = {"file": str(out), "sha256": sha256_file(out), "scored_at": iso(utcnow())}
    save_round(round_dir, state)
    return evidence


def score_round(round_dir: str | Path, **kwargs: Any) -> Dict[str, Any]:
    return asyncio.run(score_round_async(round_dir, **kwargs))


def _add_open_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--round-dir", required=True)
    parser.add_argument("--round-id")
    parser.add_argument("--subject-uid", default=DEFAULT_SUBJECT_UID)
    parser.add_argument("--subject-type", default=DEFAULT_SUBJECT_TYPE)
    parser.add_argument("--reference-station", default=DEFAULT_REFERENCE_STATION)
    parser.add_argument("--species", default="PM25", choices=["PM25", "PM10"])
    parser.add_argument("--tune-start", required=True)
    parser.add_argument("--tune-end", required=True)
    parser.add_argument("--response-deadline", required=True)
    parser.add_argument("--holdout-start", required=True)
    parser.add_argument("--holdout-end", required=True)
    parser.add_argument(
        "--real-weather",
        action="store_true",
        help="use Open-Meteo archive covariates at reference-station coordinates",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    open_parser = sub.add_parser("open")
    _add_open_args(open_parser)

    collect_parser = sub.add_parser("collect")
    collect_parser.add_argument("--round-dir", required=True)
    collect_parser.add_argument("--miners", required=True)
    collect_parser.add_argument("--timeout", type=float, default=10.0)
    collect_parser.add_argument("--auth", action="store_true")
    collect_parser.add_argument("--wallet", default="aeroloop-test-owner")
    collect_parser.add_argument("--validator-hotkey", default="owner")
    collect_parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    collect_parser.add_argument("--ots", action="store_true", help="stamp pretruth.json with OpenTimestamps")
    collect_parser.add_argument("--verify-chain-axons", action="store_true")
    collect_parser.add_argument("--netuid", type=int)
    collect_parser.add_argument("--network", default="test")

    anchor_parser = sub.add_parser("anchor")
    anchor_parser.add_argument("--round-dir", required=True)
    anchor_parser.add_argument("--netuid", type=int, required=True)
    anchor_parser.add_argument("--hotkey-ss58", default=DEFAULT_VALIDATOR_HOTKEY_SS58)
    anchor_parser.add_argument("--mechid", type=int, default=0)
    anchor_parser.add_argument("--channel", type=int, default=0)
    anchor_parser.add_argument("--network", default="test")
    anchor_parser.add_argument("--wallet", default="aeroloop-test-owner")
    anchor_parser.add_argument("--validator-hotkey", default="owner")
    anchor_parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    anchor_parser.add_argument("--max-burn-tao", default="0")
    anchor_parser.add_argument("--dry-run", action="store_true")

    score_parser = sub.add_parser("score")
    score_parser.add_argument("--round-dir", required=True)
    score_parser.add_argument("--set-weights", action="store_true")
    score_parser.add_argument("--netuid", type=int)
    score_parser.add_argument("--wallet", default="aeroloop-test-owner")
    score_parser.add_argument("--validator-hotkey", default="owner")
    score_parser.add_argument("--wallet-path", default="~/.bittensor/wallets")

    args = parser.parse_args()
    if args.command == "open":
        state = asyncio.run(open_round(
            args.round_dir,
            round_id=args.round_id,
            subject_uid=args.subject_uid,
            subject_type=args.subject_type,
            reference_station=args.reference_station,
            species=args.species,
            tune_start=parse_time(args.tune_start),
            tune_end=parse_time(args.tune_end),
            response_deadline=parse_time(args.response_deadline),
            holdout_start=parse_time(args.holdout_start),
            holdout_end=parse_time(args.holdout_end),
            real_weather=args.real_weather,
        ))
        print(json.dumps({
            "status": "open",
            "round_id": state["round_id"],
            "tune_rows": state["tune_source"]["row_count"],
        }, indent=2))
        return

    if args.command == "collect":
        miners = load_miner_config(args.miners)
        header_factories = None
        if args.auth:
            import bittensor as bt

            wallet_obj = bt.Wallet(
                name=args.wallet,
                hotkey=args.validator_hotkey,
                path=str(Path(args.wallet_path).expanduser()),
            )
            header_factories = header_factories_from_wallet(wallet_obj, miners)
        state = collect_responses(
            args.round_dir,
            miners,
            header_factories=header_factories,
            timeout=args.timeout,
            use_ots=args.ots,
            verify_chain_axons=args.verify_chain_axons,
            netuid=args.netuid,
            network=args.network,
            wallet=args.wallet,
            validator_hotkey=args.validator_hotkey,
            wallet_path=args.wallet_path,
        )
        print(json.dumps({"status": state["status"], "pretruth": state["pretruth"]}, indent=2, sort_keys=True))
        return

    if args.command == "anchor":
        artifact = anchor_pretruth_to_channel(
            args.round_dir,
            netuid=args.netuid,
            hotkey_ss58=args.hotkey_ss58,
            mechid=args.mechid,
            channel=args.channel,
            network=args.network,
            wallet=args.wallet,
            validator_hotkey=args.validator_hotkey,
            wallet_path=args.wallet_path,
            max_burn_tao=args.max_burn_tao,
            submit=not args.dry_run,
        )
        print(json.dumps({
            "status": artifact["status"],
            "pretruth_sha256": artifact["pretruth_sha256"],
            "extrinsic_id": (artifact.get("submit_result") or {}).get("extrinsic_id"),
            "block": artifact.get("readback", {}).get("block"),
            "timing_proof": artifact.get("timing_proof"),
        }, indent=2, sort_keys=True))
        return

    evidence = score_round(
        args.round_dir,
        set_weights=args.set_weights,
        wallet=args.wallet,
        validator_hotkey=args.validator_hotkey,
        wallet_path=args.wallet_path,
        netuid=args.netuid,
    )
    print(json.dumps({
        "status": "scored",
        "weights": evidence["weights"],
        "chain": evidence.get("chain"),
    }, indent=2, sort_keys=True))
    if args.set_weights and not evidence.get("chain", {}).get("weights_submitted"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
