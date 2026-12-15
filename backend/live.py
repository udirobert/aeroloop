"""Live tournament: commit proposals before their future truth exists.

The offline tournament scores proposals on a holdout window that was already
visible to the code that built the prompt. Live mode closes that loophole:

- The proposers see only pairs whose ground truth is already stored.
- Every proposal (params + analysis + prompt hash) is hashed into a canonical
  payload at commit time; the hash later joins a daily Merkle anchor.
- Resolution scores the committed params on pairs whose timestamp is strictly
  after the tune cutoff and whose truth arrived afterwards. No auto-adoption:
  accuracy and Reppo gates still decide whether a strategy changes.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

import agent
import db
import reppo

MIN_PAIRS = 6

RESOLUTION_NOTE = (
    "scored only on pairs whose timestamp is after tune_cutoff; "
    "no auto-adoption — the accuracy and Reppo soundness gates still apply"
)


def _iso(ts: Any) -> Optional[datetime]:
    if isinstance(ts, datetime):
        return ts
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _after(ts: Any, cutoff: str) -> bool:
    t, c = _iso(ts), _iso(cutoff)
    if t is None or c is None:
        return str(ts) > cutoff
    return t.replace(tzinfo=None) > c.replace(tzinfo=None)


def _require_pairs(matched: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if len(matched) < MIN_PAIRS:
        return {
            "status": "insufficient_data",
            "error": f"need at least {MIN_PAIRS} pairs to commit; got {len(matched)}",
        }
    return None


def _proposal_payload(
    created_at: str,
    tune_cutoff: str,
    tune_n: int,
    incumbent_version: str,
    incumbent_params: Dict[str, Any],
    rec: Dict[str, Any],
    prompt_sha: str,
) -> str:
    """Canonical, order-stable payload — the bytes a third party re-hashes."""
    return json.dumps(
        {
            "v": 1,
            "kind": "live-proposal",
            "created_at": created_at,
            "tune_cutoff": tune_cutoff,
            "tune_n": tune_n,
            "incumbent_version": incumbent_version,
            "incumbent_params": incumbent_params,
            "proposer": rec["proposer"],
            "model": rec.get("model"),
            "uses_serv": bool(rec.get("uses_serv")),
            "analysis": rec.get("analysis"),
            "params": rec.get("params"),
            "prompt_sha256": prompt_sha,
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _commit_one(
    rec: Dict[str, Any],
    tune_cutoff: str,
    tune_n: int,
    incumbent_version: str,
    incumbent_params: Dict[str, Any],
    prompt_sha: str,
    created_at: str,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "created_at": created_at,
        "tune_cutoff": tune_cutoff,
        "tune_n": tune_n,
        "proposer": rec["proposer"],
        "label": rec.get("label"),
        "model": rec.get("model"),
        "uses_serv": bool(rec.get("uses_serv")),
        "status": "failed",
        "error": rec.get("error"),
        "params": rec.get("params"),
        "analysis": rec.get("analysis"),
        "prompt_sha256": prompt_sha,
        "commit_payload": None,
        "commit_hash": None,
        "provider_evidence": rec.get("provider_evidence"),
    }
    if rec.get("params") is not None:
        payload = _proposal_payload(
            created_at, tune_cutoff, tune_n, incumbent_version,
            incumbent_params, rec, prompt_sha,
        )
        row["status"] = "pending_future_truth"
        row["commit_payload"] = payload
        row["commit_hash"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    rid = db.save_live_commitment(row)
    return db.get_live_commitment(rid)


def commit_proposals(
    matched: List[Dict[str, Any]],
    proposers: Optional[List[Dict[str, Any]]] = None,
    call: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Ask every proposer now, hash the answers, persist before future truth.

    matched: [{station_id, timestamp, inputs, actual}] that the caller has
    already assembled from stored predictions + stored truth. `proposers=[]`
    runs the deterministic heuristic entrant only (offline tests).
    """
    insuff = _require_pairs(matched)
    if insuff:
        return insuff

    call = call or agent.call_llm
    ordered = sorted(matched, key=lambda m: m["timestamp"])
    tune_cutoff = str(ordered[-1]["timestamp"])
    incumbent_version, incumbent_params = agent._incumbent()
    tune_errors = agent._errors_for(incumbent_params, matched)
    system, user = agent.build_messages(tune_errors, incumbent_params)
    prompt_sha = hashlib.sha256(
        (system + "\n" + user).encode("utf-8")
    ).hexdigest()
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user}]
    created_at = db._utcnow()

    recs: List[Dict[str, Any]] = []
    for cfg in (agent.load_proposers() if proposers is None else proposers):
        rec: Dict[str, Any] = {
            "proposer": cfg["name"], "label": cfg.get("label", cfg["name"]),
            "model": None, "uses_serv": bool(cfg.get("uses_serv")),
            "status": None, "error": None, "analysis": None, "params": None,
            "provider_evidence": None,
        }
        resolved, missing = agent.resolve_proposer(cfg)
        if resolved is None:
            rec["status"] = "skipped"
            rec["error"] = missing
            recs.append(rec)
            continue
        rec["model"] = resolved["model"]
        r = call(
            resolved["base_url"], resolved["model"], resolved["api_key"], messages,
            price_in=resolved["price_in_per_m"], price_out=resolved["price_out_per_m"],
            token_param=resolved["token_param"],
        )
        rec.update({k: r.get(k) for k in (
            "status", "error", "analysis", "params", "latency_ms",
            "prompt_tokens", "completion_tokens", "cost_usd", "response_id",
            "finish_reason", "cached_tokens", "reasoning_tokens",
            "response_schema",
        )})
        rec["provider_evidence"] = {
            "response_id": r.get("response_id"),
            "finish_reason": r.get("finish_reason"),
            "latency_ms": r.get("latency_ms"),
            "prompt_tokens": r.get("prompt_tokens"),
            "completion_tokens": r.get("completion_tokens"),
            "cached_tokens": r.get("cached_tokens"),
            "reasoning_tokens": r.get("reasoning_tokens"),
            "cost_usd": r.get("cost_usd"),
            "response_schema": r.get("response_schema"),
        }
        recs.append(rec)

    recs.append({
        "proposer": "heuristic",
        "label": "Deterministic heuristic",
        "model": "heuristic",
        "uses_serv": False,
        "status": "ok",
        "error": None,
        "analysis": agent._fallback_analysis(tune_errors),
        "params": agent.heuristic_params(incumbent_params, tune_errors),
        "provider_evidence": None,
    })

    committed = [
        _commit_one(rec, tune_cutoff, len(ordered), incumbent_version,
                    incumbent_params, prompt_sha, created_at)
        for rec in recs
    ]
    return {
        "status": "committed",
        "created_at": created_at,
        "tune_cutoff": tune_cutoff,
        "tune_n": len(ordered),
        "incumbent_version": incumbent_version,
        "prompt_sha256": prompt_sha,
        "committed": committed,
    }


def resolve(commit_id: int, matched: List[Dict[str, Any]],
            gate: Optional[Callable[[str], Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Score a committed proposal on truth that arrived after the commit.

    Idempotent: a resolved commitment is returned as-is. Pending stays pending
    until at least one pair has timestamp > tune_cutoff.
    """
    row = db.get_live_commitment(commit_id)
    if row is None:
        return {"status": "not_found", "error": f"no live commitment {commit_id}"}
    if not row.get("commit_hash"):
        return {"status": "failed_attempt",
                "error": row.get("error") or "attempt failed before hashing"}
    if row.get("status") == "scored":
        return {"status": "already_resolved",
                "live_commitment_id": commit_id, "resolution": row["resolution"]}

    future = [m for m in matched if _after(m["timestamp"], row["tune_cutoff"])]
    if not future:
        return {"status": "pending_future_truth", "live_commitment_id": commit_id,
                "tune_cutoff": row["tune_cutoff"], "n_future": 0}

    payload = row["commit_payload"] or ""
    committed = json.loads(payload) if payload else {}
    params = committed.get("params") or row.get("params")
    incumbent_params = committed.get("incumbent_params")
    if params is None or incumbent_params is None:
        return {"status": "error", "error": "commit payload lacks params"}

    proposal = agent._score(params, future)
    incumbent = agent._score(incumbent_params, future)
    improved = (proposal.get("mae") == proposal.get("mae")  # not NaN
                and proposal["mae"] < incumbent["mae"])

    resolution: Dict[str, Any] = {
        "scored_at": db._utcnow(),
        "tune_cutoff": row["tune_cutoff"],
        "n_future": len(future),
        "future_window": {
            "from": str(min(m["timestamp"] for m in future)),
            "to": str(max(m["timestamp"] for m in future)),
        },
        "proposal": proposal,
        "incumbent": incumbent,
        "improved_on_future": improved,
        "note": RESOLUTION_NOTE,
    }
    gate = gate or reppo.run_gate
    gate_result: Dict[str, Any] = {"status": "not_run"}
    if improved:
        # Soundness judged blind, on the committed text only — after the fact
        # of accuracy but before any adoption decision.
        gate_input = agent._reppo_input(
            agent._tune_stats(agent._errors_for(incumbent_params, matched)),
            agent._errors_for(incumbent_params, matched),
            incumbent_params,
            {"analysis": committed.get("analysis"), "params": params},
            row["created_at"],
        )
        gate_result = gate(gate_input)
    resolution["soundness_gate"] = gate_result
    resolution["adoptable"] = bool(
        improved and gate_result.get("status") in ("accept", "not_configured")
    )

    db.update_live_resolution(commit_id, resolution["scored_at"], resolution)
    return {"status": "scored", "live_commitment_id": commit_id,
            "resolution": resolution}
