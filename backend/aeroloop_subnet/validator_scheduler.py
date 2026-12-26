"""Restartable SQLite scheduler for explicitly enrolled frozen waves.

Cron calls `--tick`; each tick inspects the pinned plan and, once the holdout
window has closed, runs `attempt_wave` inside a BEGIN IMMEDIATE transaction so
overlapping ticks cannot double-score. All state lives in a dedicated SQLite
file — a crashed tick rolls back and the next tick resumes from the last
checkpoint. Nothing here opens rounds, signs, submits weights or contacts the
chain; AWAITING_APPROVAL output is staging for manual review only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .scheduled_wave import PLAN, attempt_wave, inspect_wave, load_plan

SCHEMA = """
CREATE TABLE IF NOT EXISTS waves(
    id TEXT PRIMARY KEY,
    plan_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    updated TEXT NOT NULL,
    next_attempt TEXT,
    attempts INTEGER NOT NULL,
    scores TEXT NOT NULL,
    proposal TEXT,
    error TEXT
);
CREATE TABLE IF NOT EXISTS history(
    id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    report TEXT NOT NULL,
    PRIMARY KEY(id, seq)
);
"""

TERMINAL = {"AWAITING_APPROVAL", "NO_POSITIVE_IMPROVEMENT", "MANUAL_REVIEW_REQUIRED"}
MAX_ATTEMPTS = 8
RETRY_DELAY = timedelta(minutes=30)
RETRIABLE = "incomplete_waiting_for_archives_or_error_resolution"


def _fingerprint(wave: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(wave, sort_keys=True).encode()).hexdigest()


def _open_db(path: str, *, readonly: bool = False) -> sqlite3.Connection:
    target = Path(path)
    if readonly:
        if not target.is_file():
            raise ValueError(f"scheduler database does not exist: {path}")
        db = sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
    else:
        if target.exists() and target.stat().st_size > 0:
            probe = sqlite3.connect(
                target.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
            try:
                tables = {row[0] for row in probe.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                probe.close()
            if tables and not {"waves", "history"} <= tables:
                raise ValueError(f"refusing non-empty database without scheduler tables: {path}")
        db = sqlite3.connect(str(target), timeout=1)
        db.executescript(SCHEMA)
    db.row_factory = sqlite3.Row
    return db


def _close(db: sqlite3.Connection) -> None:
    try:
        db.close()
    except sqlite3.Error:
        pass


def tick(db: sqlite3.Connection, waves: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
    """One scheduler pass; each wave runs inside its own immediate transaction."""
    reports = []
    for wave in waves:
        with db:
            db.execute("BEGIN IMMEDIATE")
            fingerprint = _fingerprint(wave)
            row = db.execute("SELECT * FROM waves WHERE id=?", (wave["id"],)).fetchone()
            if row and row["plan_hash"] != fingerprint:
                reason = "plan changed after enrolment; checkpoint kept, refusing to run"
                db.execute(
                    "UPDATE waves SET status='MANUAL_REVIEW_REQUIRED', error=?,"
                    " next_attempt=NULL, updated=? WHERE id=?",
                    (reason, now.isoformat(), wave["id"]),
                )
                reports.append({"id": wave["id"], "status": "MANUAL_REVIEW_REQUIRED",
                                "error": reason})
                continue
            if row and (row["status"] in TERMINAL
                        or (row["next_attempt"] and row["next_attempt"] > now.isoformat())):
                reports.append({"id": wave["id"], "status": row["status"], "skipped": True})
                continue

            checkpoint = json.loads(row["scores"]) if row else {}
            attempts = row["attempts"] if row else 0
            proposal = None
            error = None
            next_attempt = None
            try:
                info = inspect_wave(wave, now)
                status = info["status"]
                next_attempt = info["not_before"]
                if status == "READY_TO_SCORE":
                    next_attempt = None
                    report, checkpoint, proposal = attempt_wave(wave, checkpoint, now)
                    attempts += 1
                    db.execute(
                        "INSERT INTO history VALUES(?,?,?)",
                        (wave["id"], attempts, json.dumps(report, allow_nan=False)),
                    )
                    if proposal is not None:
                        status = ("AWAITING_APPROVAL" if any(proposal["weights"].values())
                                  else "NO_POSITIVE_IMPROVEMENT")
                    elif report["status"] == RETRIABLE and attempts < MAX_ATTEMPTS:
                        status = "RETRY_PENDING"
                        next_attempt = (now + RETRY_DELAY).isoformat()
                        error = "Incomplete archives or scoring error; see attempt report"
                    else:
                        status = "MANUAL_REVIEW_REQUIRED"
                        error = report.get("aggregation_error") or "Retry limit reached; inspect reports"
            except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError) as exc:
                status, error, next_attempt, proposal = "MANUAL_REVIEW_REQUIRED", str(exc), None, None
            db.execute(
                """INSERT OR REPLACE INTO waves
                   (id, plan_hash, status, updated, next_attempt, attempts, scores, proposal, error)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    wave["id"], fingerprint, status, now.isoformat(), next_attempt, attempts,
                    json.dumps(checkpoint, allow_nan=False),
                    json.dumps(proposal, allow_nan=False) if proposal is not None else None,
                    error,
                ),
            )
            reports.append({"id": wave["id"], "status": status, "error": error})
    return reports


def status_report(db: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = db.execute(
        "SELECT id, status, attempts, scores, next_attempt, error, updated FROM waves ORDER BY id"
    ).fetchall()
    return [{
        "id": row["id"],
        "status": row["status"],
        "attempts": row["attempts"],
        "scored_rounds": len(json.loads(row["scores"])),
        "next_attempt": row["next_attempt"],
        "error": row["error"],
        "updated": row["updated"],
    } for row in rows]


def export_wave(db: sqlite3.Connection, wave: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    """Stage one wave's scores and attempt reports into a NEW directory."""
    wave_id = wave["id"]
    db.execute("BEGIN")
    row = db.execute("SELECT * FROM waves WHERE id=?", (wave_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown wave id: {wave_id}")
    if row["plan_hash"] != _fingerprint(wave):
        raise ValueError(f"{wave_id}: stored checkpoint belongs to a different plan")
    scores = json.loads(row["scores"])
    for name in scores:
        if not name or name in (".", "..") or Path(name).name != name:
            raise ValueError(f"unsafe round name in checkpoint: {name!r}")
    out_dir.mkdir(parents=True, exist_ok=False)  # exclusive: must not already exist
    for name, score in scores.items():
        round_dir = out_dir / name
        round_dir.mkdir()
        (round_dir / "score.json").write_text(json.dumps(score, indent=2, allow_nan=False) + "\n")
    if row["proposal"]:
        (out_dir / "aggregate.json").write_text(
            json.dumps(json.loads(row["proposal"]), indent=2, allow_nan=False) + "\n")
    attempts = [json.loads(r["report"]) for r in db.execute(
        "SELECT report FROM history WHERE id=? ORDER BY seq", (wave_id,))]
    (out_dir / "attempts.json").write_text(json.dumps(attempts, indent=2, allow_nan=False) + "\n")
    return {
        "id": wave_id,
        "status": row["status"],
        "exported_rounds": sorted(scores),
        "attempts": len(attempts),
        "out": str(out_dir),
        "note": "staging for manual review; nothing is submitted or published automatically",
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=str(PLAN), help="enrolled wave plan JSON")
    parser.add_argument("--db", help="dedicated scheduler SQLite file")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="inspect only; no db or writes")
    mode.add_argument("--tick", action="store_true", help="run one scheduler pass")
    mode.add_argument("--status", action="store_true", help="read-only wave status")
    mode.add_argument("--export", metavar="WAVE_ID", help="export one wave to --out")
    parser.add_argument("--out", help="new directory for --export")
    args = parser.parse_args(argv)

    def emit(document: Any, code: int) -> int:
        print(json.dumps(document, indent=2))
        return code

    if args.dry_run or not any([args.tick, args.status, args.export]):
        try:
            now = datetime.now(timezone.utc)
            plan_path = Path(args.plan)
            waves = load_plan(plan_path)
            inspections = []
            for wave in waves:
                try:
                    inspections.append(inspect_wave(wave, now))
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, AttributeError) as exc:
                    inspections.append({"id": wave.get("id"), "status": "MANUAL_REVIEW_REQUIRED",
                                        "error": str(exc)})
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            return emit({"status": "error", "error": str(exc)}, 1)
        code = 1 if any(i["status"] == "MANUAL_REVIEW_REQUIRED" for i in inspections) else 0
        return emit({"status": "error" if code else "ok",
                     "mode": "dry-run", "waves": inspections}, code)

    if not args.db:
        return emit({"status": "error", "error": "this mode requires --db"}, 1)

    if args.status:
        try:
            db = _open_db(args.db, readonly=True)
            try:
                rows = status_report(db)
            finally:
                _close(db)
        except (OSError, ValueError, sqlite3.Error) as exc:
            return emit({"status": "error", "error": str(exc)}, 1)
        code = 1 if any(r["status"] == "MANUAL_REVIEW_REQUIRED" for r in rows) else 0
        return emit({"status": "error" if code else "ok", "mode": "status", "waves": rows}, code)

    if args.export:
        if not args.out:
            return emit({"status": "error", "error": "--export requires --out"}, 1)
        out_dir = Path(args.out)
        try:
            waves = load_plan(Path(args.plan))
            wave = next((w for w in waves if w["id"] == args.export), None)
            if wave is None:
                raise ValueError(f"wave {args.export} is not in the supplied plan")
            resolved = out_dir.resolve()
            for candidate in waves:
                source = Path(candidate["source"]).resolve()
                if resolved == source or source in resolved.parents:
                    raise ValueError("refusing to export inside a wave source directory")
            db = _open_db(args.db, readonly=True)
            try:
                result = export_wave(db, wave, out_dir)
            finally:
                _close(db)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error) as exc:
            return emit({"status": "error", "error": str(exc)}, 1)
        return emit({"status": "ok", "mode": "export", **result}, 0)

    # --tick
    try:
        waves = load_plan(Path(args.plan))
        resolved_db = Path(args.db).resolve()
        for wave in waves:
            source = Path(wave["source"]).resolve()
            if resolved_db == source or source in resolved_db.parents:
                raise ValueError("refusing to create the scheduler database inside a wave source directory")
        db = _open_db(args.db)
        try:
            reports = tick(db, waves, datetime.now(timezone.utc))
        finally:
            _close(db)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error) as exc:
        return emit({"status": "error", "error": str(exc)}, 1)
    code = 1 if any(r["status"] == "MANUAL_REVIEW_REQUIRED" for r in reports) else 0
    return emit({"status": "error" if code else "ok", "mode": "tick", "waves": reports}, code)


if __name__ == "__main__":
    sys.exit(main())
