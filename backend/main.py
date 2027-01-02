"""AeroLoop FastAPI backend: prediction + ground truth + self-improvement."""
from __future__ import annotations

import hashlib
import html
import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))  # before modules read env vars

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from og_image import render_audit_card_or_none

import agent
import base_anchor
import claims as claims_mod
import colocation
import commitments
import data_sources
import db
import evaluation
import live
import locality as locality_mod
import prediction
import trust
from models import ErrorRecord, GroundReading, Prediction, Strategy

app = FastAPI(title="AeroLoop", version="0.1.0")

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")


@app.on_event("startup")
def _startup():
    db.init_db()
    # seed strategies only once — re-seeding would refresh created_at and
    # scramble the "latest incumbent" ordering
    existing = {s["version"] for s in db.get_strategies()}
    for v, desc, params in [
        ("v1-baseline", "Trust CAMS model PM2.5 with light humidity correction.", {}),
        ("v2-improved", "Model PM2.5 + humidity/wind/precip correction + bias.",
         prediction.STRATEGY_REGISTRY["v2-improved"]["params"]),
    ]:
        if v not in existing:
            db.save_strategy(Strategy(version=v, description=desc, params=params, created_at=datetime.utcnow()))


def _resolve_strategy(version: str) -> Tuple[str, Dict[str, Any]]:
    """Return (kind, params): 'v1' baseline fn, or 'v2' parametric fn with params."""
    if version == "v1-baseline":
        return "v1", {}
    if version == "latest":
        return "v2", agent._incumbent()[1]
    # note: "latest" = incumbent; v1/v2 names are reserved seeds
    if version == "v2-improved":
        return "v2", dict(prediction.STRATEGY_REGISTRY["v2-improved"]["params"])
    stored = next((s for s in db.get_strategies() if s["version"] == version), None)
    if stored:
        params = json.loads(stored["params"])
        if params.get("kind") == "tabpfn":
            raise HTTPException(400, "tabpfn strategies are audit records; live prediction uses parametric strategies")
        return "v2", params
    raise HTTPException(400, f"unknown strategy '{version}'")


def _run_strategy(kind: str, params: Dict[str, Any], features: Dict[str, Any]) -> float:
    if kind == "v1":
        return prediction.predict("v1-baseline", features)
    return prediction.predict("v2-improved", features, params)


def _matched_pairs() -> List[Dict[str, Any]]:
    """Prediction/reading pairs: features + the actual that arrived later."""
    readings = {(r["station_id"], r["timestamp"]): r for r in db.get_readings()}
    pairs = []
    for p in db.get_predictions():
        key = (p["station_id"], p["timestamp"])
        if key in readings:
            if readings[key]["measured_pm25"] < 0:
                continue  # physically invalid reference value — never score it
            pairs.append({
                "station_id": p["station_id"],
                "timestamp": p["timestamp"],
                "inputs": json.loads(p["inputs"]),
                "actual": readings[key]["measured_pm25"],
                "source": readings[key].get("source", "unknown"),
            })
    return pairs


class PredictRequest(BaseModel):
    station_id: str = "bloomsbury"
    strategy_version: str = "latest"


@app.get("/health")
def health():
    return {"status": "ok", "stations": list(data_sources.LONDON_STATIONS.keys())}


@app.post("/predict")
async def predict(req: PredictRequest):
    if req.station_id not in data_sources.LONDON_STATIONS:
        raise HTTPException(400, "unknown station")
    lat, lon = data_sources.LONDON_STATIONS[req.station_id]
    aq = await data_sources.fetch_air_quality(lat, lon)
    wx = await data_sources.fetch_weather(lat, lon)
    features = data_sources.align_latest(aq, wx)
    # ground truth is NOT available at prediction time (saved separately)
    ts = datetime.now(timezone.utc)
    kind, params = _resolve_strategy(req.strategy_version)
    pred_val = _run_strategy(kind, params, features)
    p = Prediction(
        station_id=req.station_id,
        timestamp=ts,
        predicted_pm25=pred_val,
        confidence=0.7,
        strategy_version=req.strategy_version,
        agent_version="aeroloop-0.1",
        inputs=features,
        source_timestamps={"aq": features.get("timestamp"), "wx": features.get("timestamp")},
    )
    pid = db.save_prediction(p, kind="live")
    return {"prediction_id": pid, "prediction": p.model_dump(mode="json")}


@app.post("/ground-truth")
async def ground_truth(station_id: str, prediction_id: int):
    preds = db.get_predictions(station_id)
    target = next((p for p in preds if p["id"] == prediction_id), None)
    if not target:
        raise HTTPException(404, "prediction not found")
    ts = datetime.fromisoformat(target["timestamp"])
    # Real truth first: LAQN hourly PM2.5 where the site measures it and the
    # reading is old enough to be published. Labelled synthetic fallback.
    actual = await data_sources.laqn_reading_for(station_id, ts)
    if actual is not None:
        source = "LAQN (real monitor, ratified)"
    else:
        model_pm25 = (json.loads(target["inputs"]).get("pm25_model") if target["inputs"] else None) or 10.0
        actual = data_sources.synthetic_ground_reading(station_id, ts, model_pm25)
        source = "synthetic (offline stand-in)"
    reading = GroundReading(station_id=station_id, timestamp=ts,
                            measured_pm25=actual, source=source)
    rid = db.save_reading(reading)
    err = target["predicted_pm25"] - actual
    db.save_error(ErrorRecord(
        prediction_id=prediction_id, station_id=station_id, timestamp=ts,
        predicted=target["predicted_pm25"], actual=actual, error=err,
        abs_error=abs(err), squared_error=err * err,
    ))
    return {"reading_id": rid, "measured_pm25": actual, "error": err, "source": source}


@app.get("/evaluate")
def evaluate(strategy_version: str = "latest"):
    kind, params = _resolve_strategy(strategy_version)
    pairs = _matched_pairs()
    norm = [
        {"station_id": m["station_id"], "timestamp": m["timestamp"],
         "predicted_pm25": _run_strategy(kind, params, m["inputs"])}
        for m in pairs
    ]
    readings = [
        {"station_id": m["station_id"], "timestamp": m["timestamp"], "measured_pm25": m["actual"]}
        for m in pairs
    ]
    result = evaluation.evaluate(norm, readings)
    result["strategy_version"] = strategy_version
    result["truth_sources"] = sorted({m["source"] for m in pairs})
    return result


@app.post("/self-improve")
def self_improve(x_admin_token: Optional[str] = Header(default=None)):
    _admin(x_admin_token)
    pairs = _matched_pairs()
    if len(pairs) < 6:
        raise HTTPException(400, f"need >=6 matched prediction/reading pairs, have {len(pairs)}")
    return agent.run_self_improvement(pairs)


@app.post("/tournament")
def tournament(x_admin_token: Optional[str] = Header(default=None)):
    _admin(x_admin_token)
    pairs = _matched_pairs()
    if len(pairs) < 6:
        raise HTTPException(400, f"need >=6 matched prediction/reading pairs, have {len(pairs)}")
    return agent.run_tournament(pairs)


@app.get("/tournament/runs")
def tournament_runs(limit: int = 20):
    return db.get_tournament_runs(limit)


@app.get("/tournament/runs/{run_id}")
def tournament_run(run_id: int):
    run = db.get_tournament_run(run_id)
    if run is None:
        raise HTTPException(404, f"tournament run {run_id} not found")
    return run


# ---------------------------------------------------------------------------
# Live tournament — proposals hashed before their future truth exists
# ---------------------------------------------------------------------------

@app.get("/tournament/live")
def tournament_live(limit: int = 20):
    out = []
    for r in db.get_live_commitments(max(1, min(limit, 100))):
        res = r.get("resolution") or {}
        out.append({
            "id": r["id"], "created_at": r["created_at"],
            "tune_cutoff": r["tune_cutoff"], "tune_n": r["tune_n"],
            "proposer": r["proposer"], "label": r["label"],
            "model": r["model"], "uses_serv": r["uses_serv"],
            "status": r["status"], "error": r["error"],
            "commit_hash": r["commit_hash"], "anchor_id": r["anchor_id"],
            "resolved_at": r["resolved_at"],
            "improved_on_future": res.get("improved_on_future"),
            "n_future": res.get("n_future"),
        })
    return out


@app.get("/tournament/live/{commit_id}")
def tournament_live_one(commit_id: int):
    view = commitments.live_commitment(commit_id)
    if view is None:
        raise HTTPException(404, f"live commitment {commit_id} not found")
    return view


@app.post("/tournament/live/commit")
def tournament_live_commit(x_admin_token: Optional[str] = Header(default=None)):
    _admin(x_admin_token)
    out = live.commit_proposals(_matched_pairs())
    if out.get("status") == "insufficient_data":
        raise HTTPException(400, out["error"])
    return out


@app.post("/tournament/live/{commit_id}/resolve")
def tournament_live_resolve(
    commit_id: int, x_admin_token: Optional[str] = Header(default=None)
):
    _admin(x_admin_token)
    out = live.resolve(commit_id, _matched_pairs())
    if out.get("status") == "not_found":
        raise HTTPException(404, out["error"])
    if out.get("status") == "failed_attempt":
        raise HTTPException(400, out.get("error") or "failed attempt")
    return out


# ---------------------------------------------------------------------------
# Commitments & anchors — public proof a prediction predates its truth
# ---------------------------------------------------------------------------

def _admin(token: Optional[str]) -> None:
    """Mutating anchor endpoints need X-Admin-Token == ADMIN_TOKEN when set."""
    required = os.getenv("ADMIN_TOKEN")
    if required and token != required:
        raise HTTPException(401, "invalid or missing X-Admin-Token")


@app.get("/commitments/prediction/{prediction_id}")
def commitment(prediction_id: int):
    view = commitments.prediction_commitment(prediction_id)
    if view is None:
        raise HTTPException(404, f"prediction {prediction_id} not found")
    return view


@app.get("/anchors")
def anchors(limit: int = 60):
    out = db.get_anchors(min(200, max(1, limit)))
    for a in out:
        a["chains"] = db.get_anchor_chains(a["id"])
    return out


@app.post("/anchors/build")
def anchors_build(date: Optional[str] = None, force: bool = False,
                  x_admin_token: Optional[str] = Header(default=None)):
    _admin(x_admin_token)
    day = date or (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    built = commitments.build_batch(day, force=force)
    if built.get("status") in ("error", "empty", "exists"):
        status_code = 400 if built.get("status") == "error" else 200
        if built.get("status") == "error":
            raise HTTPException(status_code, built["error"])
        return built

    # each downstream anchor degrades independently
    ots = commitments.stamp_ots(day)
    base = base_anchor.anchor_root(built["root"])
    db.update_anchor(
        built["id"],
        base_status=base["status"], base_network=base["network"],
        base_chain_id=base["chain_id"], base_tx=base["tx_hash"],
        base_block=base["block"], base_block_time=base.get("block_time"),
        base_error=base["error"],
    )
    if base.get("tx_hash"):
        db.add_anchor_chain(built["id"], base)
    built["ots"] = ots
    built["base"] = base
    built["chains"] = db.get_anchor_chains(built["id"])
    built["explorer_url"] = base.get("explorer_url")
    return built


@app.post("/anchors/{anchor_id}/chains/anchor")
def anchors_chain_anchor(anchor_id: int, chain_id: Optional[int] = None,
                         x_admin_token: Optional[str] = Header(default=None)):
    """Anchor an already published Merkle root on another chain.

    Used to put a root first anchored on Base Sepolia onto Base mainnet (and
    vice versa) without rebuilding the batch; each chain's tx is recorded
    separately, so the earliest confirmed block time remains the bound.
    """
    _admin(x_admin_token)
    anchor = db.get_anchor(anchor_id)
    if anchor is None:
        raise HTTPException(404, f"anchor {anchor_id} not found")
    recorded = {c["chain_id"] for c in db.get_anchor_chains(anchor_id)}
    if anchor.get("base_tx") and anchor.get("base_chain_id") not in recorded:
        db.add_anchor_chain(anchor_id, {
            "chain_id": anchor["base_chain_id"],
            "network": anchor.get("base_network"),
            "tx_hash": anchor["base_tx"],
            "block": anchor.get("base_block"),
            "block_time": anchor.get("base_block_time"),
            "status": anchor.get("base_status"),
            "error": None,
            "explorer_url": base_anchor._explorer_url(
                anchor["base_chain_id"], anchor["base_tx"]),
        }, created_at=anchor.get("created_at") or db._utcnow())
    res = base_anchor.anchor_root(anchor["root"], chain_id=chain_id)
    if res["status"] in ("not_configured", "error", "failed"):
        raise HTTPException(400, res.get("error") or res["status"])
    db.add_anchor_chain(anchor_id, res)
    return {**res, "chains": db.get_anchor_chains(anchor_id)}


@app.post("/anchors/upgrade-ots")
def anchors_upgrade(x_admin_token: Optional[str] = Header(default=None)):
    _admin(x_admin_token)
    return {"results": commitments.upgrade_pending_ots()}


@app.post("/demo-day")
def demo_day(hours: int = 24, x_admin_token: Optional[str] = Header(default=None)):
    """Simulate a day of predictions + delayed ground truth across all stations.

    Makes the whole loop demoable offline in one call. Every pair is saved with
    a backdated timestamp so tune/holdout splits behave like real time series.
    Admin-gated: this injects labelled synthetic rows.
    """
    _admin(x_admin_token)
    rng = random.Random()
    n = 0
    stations = list(data_sources.LONDON_STATIONS)
    for i in range(hours):
        ts = datetime.now(timezone.utc) - timedelta(hours=hours - i)
        for st in stations:
            feats = {
                "pm25_model": round(rng.uniform(5, 30), 1),
                "no2_model": round(rng.uniform(10, 60), 1),
                "humidity": round(rng.uniform(50, 95), 1),
                "wind_speed": round(rng.uniform(2, 15), 1),
                "temperature": round(rng.uniform(5, 20), 1),
                "precipitation": round(max(0.0, rng.gauss(0, 1.2)), 2),
                "timestamp": ts.isoformat(),
            }
            pred_val = prediction.predict("v1-baseline", feats)
            actual = data_sources.synthetic_ground_reading(st, ts, feats["pm25_model"])
            p = Prediction(
                station_id=st, timestamp=ts, predicted_pm25=pred_val, confidence=0.7,
                strategy_version="v1-baseline", agent_version="aeroloop-0.1",
                inputs=feats, source_timestamps={"simulated": ts.isoformat()},
            )
            pid = db.save_prediction(p, kind="simulated")
            db.save_reading(GroundReading(
                station_id=st, timestamp=ts, measured_pm25=actual,
                source="synthetic demo (offline stand-in)",
            ))
            err = pred_val - actual
            db.save_error(ErrorRecord(
                prediction_id=pid, station_id=st, timestamp=ts,
                predicted=pred_val, actual=actual, error=err,
                abs_error=abs(err), squared_error=err * err,
            ))
            n += 1
    return {"simulated_pairs": n, "stations": stations, "hours": hours}


@app.get("/strategies")
def strategies():
    return db.get_strategies()


@app.get("/reference-sites")
def reference_sites(species: Optional[str] = None,
                    qualifying: Optional[bool] = None):
    return db.get_reference_sites(species=species, qualifying=qualifying)


@app.get("/trust")
def trust_report(subject: str = "cams_raw"):
    try:
        return trust.trust_report(subject)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/colocation")
def colocation_report(species: str = "PM25"):
    return colocation.colocation_report(species)


@app.get("/sensor-trust")
def sensor_trust(species: Optional[str] = None):
    """Latest sensor-vs-reference audit per (uid, species), with coords."""
    sensors = {s["uid"]: s for s in db.get_sensors()}
    refs = {r["code"]: r for r in db.get_reference_sites()}
    out = []
    for a in db.get_sensor_audits(species=species):
        s = sensors.get(a["uid"]) or {}
        ref = refs.get(a["reference"]) or {}
        normalized = dict(a)
        normalized["score"] = trust.rescore_stored_score(a.get("score") or {}, a["species"])
        normalized["median_dev_pct"] = trust.median_signed_deviation_pct(normalized["score"])
        out.append({**normalized,
                    "sensor_lat": s.get("lat"), "sensor_lon": s.get("lon"),
                    "ref_lat": ref.get("lat"), "ref_lon": ref.get("lon"),
                    "ref_network": ref.get("network"),
                    "ref_name": ref.get("name")})
    return out


@app.get("/sensors")
def sensors():
    """Listed low-cost sensors (uid, coords, indoor flag, source)."""
    return [{"uid": s["uid"], "source": s["source"], "lat": s.get("lat"),
             "lon": s.get("lon"), "indoor": s["indoor"]}
            for s in db.get_sensors()]


@app.get("/map-data")
def map_data():
    """Coverage-map payload in one slim response.

    Replaces three calls (reference-sites + sensors + sensor-trust) with
    exactly the fields the map draws: qualifying refs deduped by code, listed
    sensor coords, and audit edges for every species so the client can
    re-tint on species change without refetching.
    """
    sensors = {s["uid"]: s for s in db.get_sensors()}
    refs = {}
    for r in db.get_reference_sites():
        if r["qualifies"]:
            refs.setdefault(r["code"], r)
    audits = []
    for a in db.get_sensor_audits():
        s = sensors.get(a["uid"]) or {}
        ref = refs.get(a["reference"]) or {}
        audits.append({
            "uid": a["uid"], "species": a["species"],
            "reference": a["reference"], "distance_m": a["distance_m"],
            "status": (trust.rescore_stored_score(a.get("score") or {}, a["species"])
                       .get("status") or "unknown"),
            "sensor_lat": s.get("lat"), "sensor_lon": s.get("lon"),
            "ref_lat": ref.get("lat"), "ref_lon": ref.get("lon")})
    return {
        "references": [{"code": r["code"], "name": r.get("name"),
                        "network": r["network"], "lat": r.get("lat"),
                        "lon": r.get("lon")} for r in refs.values()],
        "sensors": [{"uid": s["uid"], "lat": s.get("lat"), "lon": s.get("lon"),
                     "indoor": s["indoor"]} for s in sensors.values()],
        "audits": audits,
    }


@app.get("/api/locality")
def locality_lookup(lat: Optional[float] = None, lon: Optional[float] = None,
                    place: Optional[str] = None):
    """What does AeroLoop know near a point — honest three-state verdict."""
    if lat is None or lon is None:
        if not place:
            raise HTTPException(400, "pass lat & lon, or a place name")
        hit = locality_mod.geocode_place(place)
        if hit is None:
            raise HTTPException(404, "place not found or geocoder unavailable — try lat & lon")
        lat, lon = hit["lat"], hit["lon"]
        place = hit.get("display") or place
    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        raise HTTPException(400, "coordinates out of range")
    return locality_mod.locality_report(lat, lon, place=place)


class NudgeRequest(BaseModel):
    lat: float
    lon: float
    place_label: Optional[str] = None
    email: Optional[str] = None
    context: Optional[str] = None


@app.post("/api/nudges", status_code=201)
def create_nudge(n: NudgeRequest):
    """Capture demand for a locality. Email is optional; the click counts
    either way. Exact coordinates and emails are never exposed publicly."""
    if not (-90 <= n.lat <= 90) or not (-180 <= n.lon <= 180):
        raise HTTPException(400, "coordinates out of range")
    if n.email is not None and ("@" not in n.email or len(n.email) > 200):
        raise HTTPException(400, "invalid email")
    rowid = db.save_nudge(n.lat, n.lon, n.place_label, n.email, n.context)
    grid = db.get_nudge_grid()
    return {"recorded": True, "id": rowid, "total_nudges": grid["total"]}


@app.get("/api/nudges")
def nudge_grid():
    """Public demand map: nudge counts aggregated to ~25 km grid cells.
    No emails, no exact locations, no labels."""
    return db.get_nudge_grid()


FUNNEL_EVENTS = {"consultancies_view", "pilot_email_click"}


class FunnelRequest(BaseModel):
    event: str
    utm_source: Optional[str] = None
    utm_campaign: Optional[str] = None


def _clean_utm(value: Optional[str], default: str) -> str:
    cleaned = "".join(ch for ch in (value or "").strip().lower()
                      if ch.isalnum() or ch in " ._-:")
    return cleaned[:80] or default


@app.post("/api/funnel", status_code=201)
def create_funnel_event(f: FunnelRequest):
    """Record a funnel count (consultancy page view / pilot email click).
    Counts only — no IP, user-agent or email is stored or returned."""
    if f.event not in FUNNEL_EVENTS:
        raise HTTPException(400, f"unknown funnel event: {f.event}")
    rowid = db.save_funnel_event(
        f.event,
        _clean_utm(f.utm_source, "direct"),
        _clean_utm(f.utm_campaign, ""),
    )
    return {"recorded": True, "id": rowid}


@app.get("/api/funnel")
def funnel_counts():
    """Public funnel aggregates by event/source/campaign/day. Counts only."""
    return db.get_funnel_counts()


@app.get("/commitments/recent")
def commitments_recent(limit: int = 8):
    """Recent committed predictions, each with its verification view."""
    limit = max(1, min(limit, 50))
    preds = [p for p in reversed(db.get_predictions())
             if p.get("commit_hash")]
    out = []
    for p in preds[:limit]:
        view = commitments.prediction_commitment(p["id"])
        if view:
            out.append({
                "prediction_id": p["id"],
                "station_id": p["station_id"],
                "timestamp": p["timestamp"],
                "committed_at": p["committed_at"],
                "commit_hash": p["commit_hash"],
                "hash_matches": view.get("hash_matches"),
                "anchor": view.get("anchor"),
            })
    return out


# ---------------------------------------------------------------------------
# Certificate short route — the link printed on the artifact itself
@app.get("/c/{uid}", include_in_schema=False)
def certificate_shortlink(uid: str, species: str = "PM25"):
    from fastapi.responses import RedirectResponse

    return RedirectResponse(
        url=f"/appendix/{uid}?species={species}&format=html", status_code=302
    )


@app.get("/c/{uid}/{species}/{window}", include_in_schema=False)
def certificate_versioned_shortlink(uid: str, species: str, window: str):
    """The versioned permanent link — one sensor, one species, one audited week."""
    from fastapi.responses import RedirectResponse

    return RedirectResponse(
        url=f"/appendix/{uid}?species={species}&window={window}&format=html",
        status_code=302,
    )


# Verification appendix — one sensor, one species, one audited window
# ---------------------------------------------------------------------------

OGL_ATTRIBUTION = ("Contains Breathe London data licensed under the Open "
                   "Government License v3.0")
OGL_URL = "https://www.breathelondon.org/"

APPENDIX_NOTES = [
    "Indicative comparison against US EPA-style sensor performance targets, "
    "not certification. AeroLoop does not issue MCERTS/CEN classifications.",
    "Reference sites qualify empirically (>= 75% of probed hours returned "
    "data), never by network metadata.",
    "Daily averages keep days with >= 18 of 24 paired hours (75%).",
    "The drift flag is an AeroLoop heuristic, not an EPA criterion.",
    "Pairs with a physically invalid (negative) concentration are dropped "
    "before scoring; the count is reported below.",
]


def _species_label(species: str) -> str:
    return "PM2.5" if species == "PM25" else species


def _appendix_payload(uid: str, species: str,
                      window: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if window:
        audit = db.get_sensor_audit_window(uid, species, window)
    else:
        audit = next((a for a in db.get_sensor_audits(species=species)
                      if a["uid"] == uid), None)
    if audit is None:
        return None
    # honesty about versions: if this pinned window is not the latest evidence,
    # the card says so — a versioned link never pretends to be current
    latest = next((a for a in db.get_sensor_audits(species=species)
                   if a["uid"] == uid), None)
    superseded = bool(latest and window
                      and latest.get("window_start") != audit.get("window_start"))
    sensor = next((s for s in db.get_sensors() if s["uid"] == uid), None) or {}
    ref = next((r for r in db.get_reference_sites(species=species)
                if r["code"] == audit["reference"]), None) or {}
    score = trust.rescore_stored_score(audit.get("score") or {}, species)

    attribution = None
    if "breathe" in f"{ref.get('network', '')} {ref.get('name', '')}".lower():
        attribution = {"license": "OGL v3.0",
                       "text": OGL_ATTRIBUTION, "url": OGL_URL}

    payload: Dict[str, Any] = {
        "kind": "aeroloop-verification-appendix",
        "version": 1,
        "generated_at": datetime.now(timezone.utc)
        .isoformat().replace("+00:00", "Z"),
        "subject": {
            "uid": uid, "species": species,
            "sensor_type": audit.get("sensor_type"),
            "source": sensor.get("source"),
            "lat": sensor.get("lat"), "lon": sensor.get("lon"),
            "indoor": sensor.get("indoor"),
        },
        "reference": {
            "code": audit["reference"], "name": ref.get("name"),
            "network": ref.get("network"), "species": ref.get("species"),
            "lat": ref.get("lat"), "lon": ref.get("lon"),
            "distance_m": audit.get("distance_m"),
        },
        "pinned_window": window or None,
        "superseded_by_newer_audit": superseded,
        "audit": {
            "window_start": audit.get("window_start"),
            "window_end": audit.get("window_end"),
            "sensor_hours": audit.get("sensor_hours"),
            "reference_hours": audit.get("reference_hours"),
            "paired_hours": audit.get("paired_hours"),
            "audited_at": audit.get("audited_at"),
        },
        "score": score,
        "integrity": {
            "notes": APPENDIX_NOTES,
            "quality_filter": score.get("quality_filter"),
            "drift_note": (score.get("drift") or {}).get("note"),
            "attribution": attribution,
            "scene_url": (f"/proof-of-air?mode=atlas&species={quote(species)}"
                          f"&subject={quote(uid, safe='')}"),
        },
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    payload["payload_sha256"] = hashlib.sha256(
        canonical.encode("utf-8")).hexdigest()
    return payload


_CHECK_LABELS = {
    "completeness_ge_75pct": "Data completeness >= 75%",
    "r2_ge_0_70": "R2 >= 0.70",
    "slope_within_0_65_1_35": "Slope within 1.0 +/- 0.35",
    "intercept_within_pm5": "Intercept within +/-5 ug/m3",
    "rmse_le_7_or_nrmse_le_30pct": "RMSE <= 7 ug/m3 or NRMSE <= 30%",
    "nrmse_le_30pct": "NRMSE <= 30%",
}

_STATUS_LABELS = {
    "fit": "Fit (indicative)",
    "drifting": "Fit, but drifting (AeroLoop heuristic)",
    "unfit": "Outside the indicative targets",
    "insufficient_evidence": "Insufficient evidence",
}


def _num(v: Any, nd: int = 2) -> str:
    if v is None:
        return "&mdash;"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return html.escape(str(v))


def _appendix_html(p: Dict[str, Any]) -> str:
    s = p["score"]
    daily = s.get("daily") or {}
    subj, ref, audit = p["subject"], p["reference"], p["audit"]
    sp = _species_label(p["subject"]["species"])

    def row(label: str, value: str) -> str:
        return f"<tr><th>{html.escape(label)}</th><td>{value}</td></tr>"

    identity = "".join([
        row("Sensor", html.escape(subj["uid"])),
        row("Type", _num(subj.get("sensor_type"))),
        row("Species", html.escape(sp)),
        row("Location", f"{_num(subj.get('lat'), 4)}, {_num(subj.get('lon'), 4)}"),
        row("Reference site", f"{html.escape(str(ref.get('code')))}"
            f" &mdash; {html.escape(str(ref.get('name')) or '')}"
            f" ({html.escape(str(ref.get('network')) or '')})"),
        row("Distance", f"{_num(ref.get('distance_m'), 0)} m"),
        row("Window", f"{html.escape(str(audit.get('window_start')))}"
            f" to {html.escape(str(audit.get('window_end')))}"),
        row("Paired hours", _num(audit.get("paired_hours"))),
    ])

    metrics = "".join([
        row("Days scored", _num(s.get("n_days"))),
        row("Completeness", f"{_num((s.get('completeness') or 0) * 100, 1)}%"),
        row("R2", _num(daily.get("r2"))),
        row("Slope", _num(daily.get("slope"))),
        row("Intercept (ug/m3)", _num(daily.get("intercept"))),
        row("RMSE (ug/m3)", _num(daily.get("rmse"))),
        row("NRMSE", _num(daily.get("nrmse") and daily["nrmse"] * 100, 1) + "%"
            if daily.get("nrmse") is not None else "&mdash;"),
        row("Bias (ug/m3)", _num(daily.get("bias"))),
        row("Mean reference (ug/m3)", _num(daily.get("mean_reference"))),
    ])

    checks = "".join(
        f"<tr><th>{html.escape(_CHECK_LABELS.get(k, k))}</th>"
        f"<td class=\"{'pass' if v else 'fail'}\">"
        f"{'pass' if v else 'fail'}</td></tr>"
        for k, v in (s.get("epa_checks") or {}).items()
    )

    ws = str(audit.get("window_start") or "")[:10]
    permalink = (f"/c/{subj['uid']}/{p['subject']['species']}/{ws}"
                 if ws else f"/c/{subj['uid']}")
    permalink_html = (
        f'<p class="permalink">Versioned permanent link — this exact audited week: '
        f'<a href="{html.escape(permalink)}">{html.escape(permalink)}</a></p>')
    if p.get("superseded_by_newer_audit"):
        permalink_html += (
            '<p class="superseded">Newer evidence exists for this sensor — '
            'this card is a pinned historical version and does not claim '
            'to be current. '
            f'<a href="/c/{html.escape(subj["uid"])}'
            f'?species={html.escape(p["subject"]["species"])}">'
            'See the latest audit</a>.</p>')
    elif p.get("pinned_window"):
        permalink_html += (
            '<p class="permalink muted">This is the latest audit of this sensor — the pinned version is current.</p>')

    points = "".join(
        f"<tr><td>{html.escape(str(d['day']))}</td>"
        f"<td>{_num(d['subject'])}</td><td>{_num(d['reference'])}</td>"
        f"<td>{d['n_hours']}</td></tr>"
        for d in s.get("daily_points") or []
    )

    qf = p["integrity"].get("quality_filter") or {}
    notes = list(APPENDIX_NOTES)
    if s.get("rescored_from_stored_daily_points"):
        original = s.get("original_status") or "unknown"
        notes.insert(0,
            "This public appendix transparently recomputes the species-specific "
            "target checks from the stored daily points; the persisted row was "
            f"originally scored as {original}."
        )
    if qf.get("dropped_total"):
        dropped = qf.get("dropped") or {}
        notes.append(
            f"Quality filter removed {qf['dropped_total']} pair(s) "
            f"({dropped.get('negative_subject', 0)} negative subject, "
            f"{dropped.get('negative_reference', 0)} negative reference)."
        )
    notes_html = "".join(f"<li>{html.escape(n)}</li>" for n in notes)
    attribution = p["integrity"].get("attribution")
    attribution_html = ""
    if attribution:
        attribution_html = (
            f'<p class="muted"><a href="{html.escape(attribution["url"])}">'
            f"{html.escape(attribution['text'])}</a></p>"
        )

    status = _STATUS_LABELS.get(s.get("status"), str(s.get("status")))
    scene_url = html.escape(p["integrity"]["scene_url"])
    og_window = ("&amp;window=" + html.escape(str(audit.get("window_start"))[:10])
                 if p.get("pinned_window") else "")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>AeroLoop verification appendix &mdash; {html.escape(subj['uid'])}</title>
<meta property="og:title" content="AeroLoop audit — {html.escape(subj['uid'])} — {html.escape(status)}">
<meta property="og:description" content="Independent air-quality audit: "
"{html.escape(sp)} low-cost sensor vs reference monitor. "
"Indicative, not certification.">
<meta property="og:image" content="https://aeroloop.fly.dev/api/og/audit/{html.escape(subj['uid'])}.png?species={html.escape(subj['species'])}{og_window}">
<meta property="og:type" content="article">
<meta name="twitter:card" content="summary_large_image">
<style>
body{{font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;
color:#16181d;max-width:840px;margin:40px auto;padding:0 24px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:15px;margin:28px 0 8px;
letter-spacing:.04em;text-transform:uppercase;color:#555}}
table{{border-collapse:collapse;width:100%}}
th,td{{border-bottom:1px solid #e3e6ea;padding:6px 8px;text-align:right;
vertical-align:top}}
th{{font-weight:500;color:#444;text-align:left;width:46%}}
.pass{{color:#0a7a4a;font-weight:600}} .fail{{color:#c0392b;font-weight:600}}
.muted{{color:#666;font-size:12.5px}}
.permalink{{font-size:13px;margin:6px 0}} .permalink a{{color:#0E7C9E}}
.superseded{{font-size:13px;background:#fdf3e7;border:1px solid #e2ae59;
border-radius:8px;padding:8px 12px;margin:8px 0}}
.superseded a{{color:#8a5a00}}
.verdict{{font-size:16px;font-weight:600;margin:6px 0 0}}
footer{{margin-top:36px;border-top:1px solid #ddd;padding-top:12px}}
@media print{{body{{margin:0;max-width:none}}}}
</style></head><body>
<h1>AeroLoop &mdash; Verification appendix</h1>
<p class="muted">Subject: {html.escape(sp)} low-cost sensor vs reference monitor</p>
<p class="verdict">{html.escape(status)}</p>
{permalink_html}

<h2>Identity</h2><table>{identity}</table>
<h2>Indicative performance</h2><table>{metrics}</table>
<h2>Target checks</h2><table>{checks}</table>
<h2>Daily averages</h2><table>
<tr><th>Day</th><th>Subject</th><th>Reference</th><th>Hours</th></tr>
{points}</table>

<h2>Integrity notes</h2><ul class="muted">{notes_html}</ul>
{attribution_html}
<footer class="muted">
Generated {html.escape(p['generated_at'])} by AeroLoop, an independent
air-quality data auditor. Payload SHA-256 (canonical JSON, hash field
excluded): <code>{p['payload_sha256']}</code><br>
Machine-readable version: <code>/appendix/{html.escape(subj['uid'])}
?species={html.escape(subj['species'])}&amp;format=json</code><br>
Visual evidence scene: <a href="{scene_url}">{scene_url}</a>
</footer></body></html>"""


@app.get("/api/og/audit/{uid}.png")
def audit_og_image(uid: str, species: str = "PM25", window: Optional[str] = None):
    """The verdict as a share card — og:image for the verification appendix."""
    from fastapi.responses import Response
    payload = _appendix_payload(uid, species, window=window)
    png = render_audit_card_or_none(payload)
    if png is None:
        raise HTTPException(status_code=404, detail="no scored audit for this sensor")
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=3600"})


@app.get("/appendix/{uid}")
def appendix(uid: str, species: str = "PM25", format: str = "json",
             download: bool = False, window: Optional[str] = None):
    """Printed evidence sheet for one audited sensor (JSON or standalone HTML)."""
    if species not in trust.SPECIES:
        raise HTTPException(400, f"unknown species {species}")
    payload = _appendix_payload(uid, species, window=window)
    if payload is None:
        raise HTTPException(404, f"no {species} audit for {uid}"
                            + (f" in window {window}" if window else ""))
    safe = uid.replace(":", "-").replace("/", "-")
    if format == "html":
        resp = HTMLResponse(_appendix_html(payload))
        disp = "attachment" if download else "inline"
        resp.headers["Content-Disposition"] = (
            f'{disp}; filename="aeroloop-appendix-{safe}-{species}.html"')
        return resp
    if format != "json":
        raise HTTPException(400, "format must be json or html")
    headers = None
    if download:
        headers = {"Content-Disposition":
                   f'attachment; filename="aeroloop-appendix-{safe}-{species}.json"'}
    return JSONResponse(payload, headers=headers)


@app.get("/config")
def config():
    """Public client config: basemap tile URLs.

    CARTO ended keyless basemap access and the legacy key watermarked every
    tile ("API KEY REQUIRED") — so the default is the keyless Wikimedia
    layer (OSM data), light for both themes; the dark theme applies a
    filter client-side. A valid CARTO_API_KEY still upgrades to CARTO tiles.
    """
    key = os.environ.get("CARTO_API_KEY")
    if key:
        base = ("https://basemaps.cartocdn.com/rastertiles/{theme}/"
                f"{{z}}/{{x}}/{{y}}{{r}}.png?key={key}")
        return {
            "basemap_url": base.replace("{theme}", "light_all"),
            "basemap_url_dark": base.replace("{theme}", "dark_all"),
        }
    wm = "https://maps.wikimedia.org/osm-intl/{z}/{x}/{y}.png"
    return {"basemap_url": wm, "basemap_url_dark": wm,
            "basemap_dark_filtered": True}


@app.get("/overview")
def overview():
    """Coverage summary: reference networks, listed sensors, audit tallies.

    Location-agnostic view of what the engine can currently see and has
    scored — every number derived from the DB, nothing hardcoded.
    """
    refs = db.get_reference_sites()
    networks: Dict[str, Any] = {}
    for r in refs:
        net = networks.setdefault(
            r["network"], {"species": {}, "probed": 0, "qualifying": 0})
        net["probed"] += 1
        net["qualifying"] += int(bool(r["qualifies"]))
        sp = net["species"].setdefault(
            r["species"], {"probed": 0, "qualifying": 0})
        sp["probed"] += 1
        sp["qualifying"] += int(bool(r["qualifies"]))
    sensors: Dict[str, Any] = {}
    for s in db.get_sensors():
        src = sensors.setdefault(s["source"], {"total": 0, "indoor": 0})
        src["total"] += 1
        src["indoor"] += int(bool(s["indoor"]))
    audits: Dict[str, Any] = {}
    audited_uids = set()
    for a in db.get_sensor_audits():
        audited_uids.add(a["uid"])
        sp = audits.setdefault(a["species"], {"scored": 0, "statuses": {}})
        st = (trust.rescore_stored_score(a.get("score") or {}, a["species"])
              .get("status") or "unknown")
        sp["scored"] += 1
        sp["statuses"][st] = sp["statuses"].get(st, 0) + 1
    strats = db.get_strategies()
    engine = {
        "strategies": len(strats),
        "strategies_rejected": sum(
            1 for s in strats if "rejected" in s["version"]),
        "tournament_runs": len(db.get_tournament_runs(limit=1000)),
        "committed_predictions": sum(
            1 for p in db.get_predictions() if p.get("commit_hash")),
        "anchors": len(db.get_anchors(limit=1000)),
    }
    return {"reference_networks": networks, "sensors": sensors,
            "sensor_audits": audits, "audited_sensors": len(audited_uids),
            "engine": engine}


@app.get("/errors")
def errors():
    return db.get_errors_with_provenance()


@app.get("/wind-field")
async def wind_field():
    """u/v wind over a London grid, grib2json-style records (leaflet-velocity format)."""
    return await data_sources.get_wind_field()


@app.get("/aq-field")
async def aq_field():
    """Modelled PM2.5 + NO2 over a London grid (CAMS via Open-Meteo)."""
    return await data_sources.get_aq_field()


@app.get("/fields-timeline")
async def fields_timeline(hours: int = 24):
    """Per-hour wind + PM2.5 fields for the scene's time scrubber."""
    return await data_sources.get_fields_timeline(min(48, max(1, hours)))


def _truth_provenance(e: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Classify one error row without letting demo data masquerade as evidence."""
    if not e:
        return {
            "state": "awaiting_truth",
            "label": "awaiting truth",
            "reading_source": None,
            "commit_kind": None,
            "commit_hash": None,
            "committed_at": None,
            "commitment_url": None,
        }
    source = e.get("reading_source")
    kind = e.get("commit_kind")
    low = (source or "").lower()
    synthetic = "synthetic" in low or kind == "simulated"
    if synthetic:
        state, label = "synthetic_demo", "synthetic demo — not evidence"
    elif source and kind == "live":
        state, label = "reference_live", "reference truth · live commitment"
    elif source and kind == "hindcast":
        state, label = "reference_hindcast", "reference truth · hindcast"
    elif source:
        state, label = "reference_uncommitted", "reference truth · commitment missing"
    else:
        state, label = "unknown", "truth provenance unknown"
    return {
        "state": state,
        "label": label,
        "reading_source": source,
        "commit_kind": kind,
        "commit_hash": e.get("commit_hash"),
        "committed_at": e.get("committed_at"),
        "commitment_url": (f"/commitments/prediction/{e['prediction_id']}"
                           if e.get("commit_hash") and e.get("prediction_id") else None),
    }


def _span(rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not rows:
        return None
    ordered = sorted(rows, key=lambda r: r["timestamp"])
    return {"start": ordered[0]["timestamp"], "end": ordered[-1]["timestamp"],
            "pairs": len(ordered)}


def _correction_timeline() -> Dict[str, Any]:
    """Expose the chronological tune/holdout boundary used by the tournament."""
    matched = _matched_pairs()
    if len(matched) < 3:
        return {"available": False, "reason": "not enough matched prediction/truth pairs"}
    tune, holdout = agent._split(matched)
    windows = agent.holdout_windows(holdout)
    sources: Dict[str, int] = {}
    for row in matched:
        src = row.get("source") or "unknown"
        sources[src] = sources.get(src, 0) + 1
    return {
        "available": True,
        "tune": _span(tune),
        "holdout": _span(holdout),
        "holdout_windows": [
            {"index": i + 1, **_span(w)}
            for i, w in enumerate(windows) if _span(w)
        ],
        "source_breakdown": sources,
        "note": ("Chronological audit split derived from matched prediction/truth pairs. "
                 "It is intentionally separate from the 24-hour weather-field scrubber."),
    }


def _scene_sensor_evidence() -> Dict[str, Any]:
    """Sensor-trust atlas payload: direct evidence plus explicitly unrated nodes."""
    sensors = {s["uid"]: s for s in db.get_sensors()}
    refs_by_species: Dict[Tuple[str, str], Dict[str, Any]] = {}
    refs_by_code: Dict[str, Dict[str, Any]] = {}
    for r in db.get_reference_sites():
        refs_by_species.setdefault((r["code"], r["species"]), r)
        refs_by_code.setdefault(r["code"], r)

    latest_audits: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in db.get_sensor_audits():
        key = (row["uid"], row["species"])
        freshness = (row.get("window_end") or "", row.get("audited_at") or "")
        current = latest_audits.get(key)
        current_freshness = ((current or {}).get("window_end") or "",
                             (current or {}).get("audited_at") or "")
        if current is None or freshness >= current_freshness:
            latest_audits[key] = row

    audits = []
    audited_uids = set()
    for a in latest_audits.values():
        sensor = sensors.get(a["uid"]) or {}
        ref = refs_by_species.get((a["reference"], a["species"])) or refs_by_code.get(a["reference"]) or {}
        score = trust.rescore_stored_score(a.get("score") or {}, a["species"])
        points = score.get("daily_points") or []
        peak_subject = max((p.get("subject") for p in points), default=None)
        peak_reference = max((p.get("reference") for p in points), default=None)
        action = None
        if a["species"] == "PM10":
            peaks = [v for v in (peak_subject, peak_reference) if v is not None]
            peak = max(peaks) if peaks else None
            action = {
                "threshold_ug_m3": 190.0,
                "peak_ug_m3": peak,
                "peak_fraction_of_threshold": (peak / 190.0) if peak is not None else None,
                "note": ("UK construction/demolition dust action-level context only; "
                         "this visual comparison is not a compliance determination."),
            }
        distance = a.get("distance_m")
        tier = "verified" if distance is not None and distance <= 500 else "direct_reference"
        audits.append({
            "uid": a["uid"],
            "species": a["species"],
            "reference": a["reference"],
            "reference_name": ref.get("name"),
            "reference_network": ref.get("network"),
            "distance_m": distance,
            "sensor_lat": sensor.get("lat"),
            "sensor_lon": sensor.get("lon"),
            "sensor_indoor": sensor.get("indoor"),
            "sensor_source": sensor.get("source"),
            "ref_lat": ref.get("lat"),
            "ref_lon": ref.get("lon"),
            "window_start": a.get("window_start"),
            "window_end": a.get("window_end"),
            "paired_hours": a.get("paired_hours"),
            "audited_at": a.get("audited_at"),
            "evidence_tier": tier,
            "tier_note": ("Directly scored against a nearby empirically qualified reference monitor"
                          if tier == "verified" else
                          "Directly scored against a reference outside the verified distance band"),
            "status": score.get("status") or "unknown",
            "standard": score.get("standard"),
            "score": {
                "n_days": score.get("n_days"),
                "completeness": score.get("completeness"),
                "daily": score.get("daily"),
                "epa_checks": score.get("epa_checks"),
                "meets_epa_targets": score.get("meets_epa_targets"),
                "drift": score.get("drift"),
                "rescored_from_stored_daily_points": score.get("rescored_from_stored_daily_points", False),
                "original_standard": score.get("original_standard"),
                "original_status": score.get("original_status"),
            },
            "daily_points": points,
            "action_context": action,
            "appendix_html_url": f"/appendix/{a['uid']}?species={a['species']}&format=html",
            "appendix_json_url": f"/appendix/{a['uid']}?species={a['species']}&format=json",
        })
        audited_uids.add(a["uid"])

    nodes = []
    excluded_indoor = 0
    for s in sensors.values():
        lat, lon = s.get("lat"), s.get("lon")
        if s.get("indoor"):
            excluded_indoor += 1
            continue
        if lat is None or lon is None or abs(lat) < 0.001 or abs(lon) < 0.001:
            continue
        nodes.append({
            "uid": s["uid"], "lat": lat, "lon": lon,
            "indoor": bool(s.get("indoor")), "source": s.get("source"),
            "audited": s["uid"] in audited_uids,
        })
    return {
        "audit_note": ("Trust statuses are indicative comparisons, not certification. "
                       "Directly audited sensors carry verified direct-reference evidence. "
                       "Unrated nodes are shown only as listed sensors; no agreement or "
                       "fitness is implied. No indirect neighbourhood-consistency tier is "
                       "inferred yet, so consistent sensors remain unrated until evidence "
                       "exists for them. The PM10 action-level lens is visual context only, "
                       "not a compliance determination."),
        "audits": audits,
        "sensor_nodes": nodes,
        "counts": {
            "sensor_nodes": len(nodes),
            "audited_pairs": len(audits),
            "directly_audited_sensors": len(audited_uids),
            "consistent_sensors": 0,
            "excluded_indoor": excluded_indoor,
        },
    }


@app.get("/scene-state")
def scene_state():
    """One provenance-aware hydration payload for the Proof of Air scene."""
    latest_err: Dict[str, Any] = {}
    for e in db.get_errors_with_provenance():
        s = e["station_id"]
        if s not in latest_err or e["timestamp"] > latest_err[s]["timestamp"]:
            latest_err[s] = e

    coords: Dict[str, Tuple[float, float]] = dict(data_sources.LONDON_STATIONS)
    refs = {r["code"]: r for r in db.get_reference_sites()}
    for sid in latest_err:
        if sid.startswith("laqn:") and sid not in coords:
            ref = refs.get(sid.split(":", 1)[1]) or {}
            if ref.get("lat") is not None and ref.get("lon") is not None:
                coords[sid] = (ref["lat"], ref["lon"])

    stations = []
    for sid, (lat, lon) in coords.items():
        e = latest_err.get(sid)
        stations.append({
            "id": sid, "lat": lat, "lon": lon,
            "latest_pred": e["predicted"] if e else None,
            "latest_actual": e["actual"] if e else None,
            "error": e["error"] if e else None,
            "ts": e["timestamp"] if e else None,
            "prediction_id": e["prediction_id"] if e else None,
            "strategy_version": e.get("strategy_version") if e else None,
            "provenance": _truth_provenance(e),
        })
    strats = db.get_strategies()
    return {
        "kind": "aeroloop-proof-scene-state",
        "version": 2,
        "stations": stations,
        "strategies": [
            {"version": s["version"], "parent": s["parent_version"],
             "kept": not s["version"].endswith("-rejected"),
             "description": s["description"], "created_at": s["created_at"]}
            for s in strats
        ],
        "chapters": [
            {"version": s["version"], "verdict": "rejected" if s["version"].endswith("-rejected") else "kept",
             "t": s["created_at"]}
            for s in strats if not s["version"].startswith("v1") and not s["version"].startswith("v2")
        ],
        "correction_timeline": _correction_timeline(),
        "sensor_evidence": _scene_sensor_evidence(),
        "integrity": {
            "scene_rule": ("Synthetic demo rows are a separate visual layer and are never "
                           "presented as reference evidence."),
            "trust_note": ("Trust statuses are indicative comparisons, not certification; "
                           "unrated sensors are not implied to be fit or unfit."),
        },
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _proof_scene_html() -> HTMLResponse:
    html_path = os.path.join(FRONTEND_DIR, "scene.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return HTMLResponse(f.read())
    return HTMLResponse("<h1>proof scene not found</h1>", status_code=404)


@app.get("/proof-of-air", response_class=HTMLResponse)
def proof_of_air():
    return _proof_scene_html()


@app.get("/scene")
def scene_legacy(request: Request):
    suffix = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(f"/proof-of-air{suffix}", status_code=307)


@app.get("/subnet-evidence", response_class=HTMLResponse)
def subnet_evidence():
    html_path = os.path.join(FRONTEND_DIR, "subnet-evidence.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return f.read()
    return HTMLResponse("<h1>subnet evidence not found</h1>", status_code=404)


@app.get("/east-africa/evidence", response_class=HTMLResponse)
def east_africa_evidence_pack():
    # Retired 2027-01-02 (page-count consolidation): the Uganda evidence now
    # lives as the Uganda card on the Evidence hub. The HTML file is kept
    # unrouted in frontend/ for rollback; the JSON endpoint below stays live.
    return RedirectResponse("/evidence#uganda", status_code=307)


@app.get("/static/east-africa-evidence.json")
def east_africa_evidence_json(request: Request):
    accept = request.headers.get("accept", "")
    wants_html = "text/html" in accept and "application/json" not in accept
    if wants_html and request.query_params.get("raw") != "1":
        return RedirectResponse("/evidence#uganda", status_code=307)
    json_path = os.path.join(FRONTEND_DIR, "east-africa-evidence.json")
    if os.path.exists(json_path):
        return FileResponse(json_path, media_type="application/json")
    return JSONResponse({"error": "east africa evidence snapshot not found"}, status_code=404)


@app.get("/east-africa", response_class=HTMLResponse)
def east_africa():
    # Retired 2027-01-02, see east_africa_evidence_pack above.
    return RedirectResponse("/evidence#uganda", status_code=307)


@app.get("/evidence", response_class=HTMLResponse)
def evidence_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "evidence.html"))


@app.get("/consultancies", response_class=HTMLResponse)
def consultancies_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "consultancies.html"))


@app.get("/nearby", response_class=HTMLResponse)
def nearby_page():
    return FileResponse(os.path.join(FRONTEND_DIR, "nearby.html"))


@app.get("/feed", response_class=HTMLResponse)
def feed_page():
    # Consolidated 2027-01-02: the citation feed now lives as a section of
    # the Evidence hub; old links (and citations) redirect there.
    return RedirectResponse("/evidence#audit-feed", status_code=307)


@app.get("/stories/the-swing", response_class=HTMLResponse, include_in_schema=False)
def story_swing_page():
    """The first AeroLoop story: the midweek-to-weekend swing, server-rendered
    from the stored audit rows — every dot real."""
    from db import DB_PATH
    from story import render_page
    return HTMLResponse(render_page(DB_PATH),
                        headers={"Cache-Control": "no-cache"})


@app.get("/stories/the-swing/data.json", include_in_schema=False)
def story_swing_data():
    """The reproduction download: every number behind the story page."""
    from db import DB_PATH
    from story import swing_data_json
    return swing_data_json(DB_PATH)


@app.get("/stories/the-swing/og.png", include_in_schema=False)
def story_swing_og():
    """The migration chart as the share card — same data as the page."""
    from db import DB_PATH
    from og_image import render_story_card
    from story import load_swing
    return Response(content=render_story_card(load_swing(DB_PATH)),
                    media_type="image/png")




@app.get("/api/claims")
def claims_register():
    """Machine-readable claims register: every public claim, its evidence
    class, its status, and the artifacts that back it."""
    return claims_mod.register()


@app.get("/claims", response_class=HTMLResponse)
def claims_page():
    return HTMLResponse(claims_mod.render_page())


@app.get("/llms.txt")
def llms_txt():
    return FileResponse(os.path.join(FRONTEND_DIR, "llms.txt"), media_type="text/plain")


@app.get("/", response_class=HTMLResponse)
def dashboard():
    html_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(html_path):
        with open(html_path) as f:
            return f.read()
    return "<h1>AeroLoop</h1><p>Frontend not found.</p>"


# serve frontend assets
if os.path.isdir(FRONTEND_DIR):
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")
