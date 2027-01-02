"""Batch activation driver for the January 2027 daily-challenge cohort.

One operator session prepares, collects and anchors every cohort round whose
response deadline is still open, then writes the wave plan with pinned
pretruth hashes. The tune window is fixed across the cohort and ends before
any holdout begins, so freezing all rounds in one session keeps the
commit-before-truth property: no truth data for any holdout day exists yet.

This module is operator-run and wallet-required: collection is btauth-signed
and anchoring submits chain extrinsics. Scoring stays remote and wallet-free
through ``validator_scheduler``. Nothing here is enrolled automatically; the
operator reviews and commits the generated evidence before pushing.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from .daily_challenges import calendar
from .forward_round import (
    anchor_pretruth_to_channel,
    collect_responses,
    open_round,
    utcnow,
)
from .validator import INCENTIVE_V05
from .validator_runner import load_miner_config

ROOT = Path(__file__).resolve().parents[2]
COHORT_ROOT = ROOT / "submission/cohort-jan2027"
PLAN_PATH = Path(__file__).with_name("cohort-waves.json")
MINERS_SOURCE = ROOT / "backend" / "miners-cohort.json"
MINERS_NAME = "miners-cohort.json"
NETUID = 778
CHANNEL_BASE = 20  # wave-2 used channels 10-15; cohort rounds allocate 20 upward
ESTIMATED_ANCHOR_FEE_TAO = 0.015

REQUIRED_FILES = ("round.json", "pretruth.json", "pretruth.json.ots", "chain-anchor.json")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()



def _build_header_factories(wallet: str, validator_hotkey: str, wallet_path: str, miners: list) -> dict:
    """Load the validator wallet and sign btauth headers. Isolated for testing."""
    import bittensor as bt

    from .validator_runner import header_factories_from_wallet

    wallet_obj = bt.Wallet(
        name=wallet,
        hotkey=validator_hotkey,
        path=str(Path(wallet_path).expanduser()),
    )
    return header_factories_from_wallet(wallet_obj, miners)


def validate_cohort_roster(miners: list) -> None:
    """Require explicit, unique operator labels for weight-bearing cohort seats.

    This is an admission-control mitigation, not cryptographic proof of identity.
    It prevents one declared operator from occupying multiple weight-bearing
    seats in the reviewed cohort roster; undeclared sybil identities remain a
    documented limitation of open registration.
    """
    missing = [
        str(miner.get("id"))
        for miner in miners
        if not isinstance(miner.get("operator"), str) or not miner.get("operator", "").strip()
    ]
    if missing:
        raise ValueError(
            "cohort roster requires an explicit operator for every weight-bearing seat; "
            f"missing: {', '.join(missing)}"
        )

    required = ("id", "uid", "hotkey", "url")
    seen_fields: dict[str, dict[str, str]] = {field: {} for field in required}
    seen_operators: dict[str, str] = {}
    for miner in miners:
        miner_id = str(miner.get("id", "<missing>")).strip() or "<missing>"
        for field in required:
            value = str(miner.get(field, "")).strip()
            if not value:
                raise ValueError(f"cohort miner {miner_id!r} is missing required {field}")
            key = value.casefold() if field in {"hotkey", "url"} else value
            prior = seen_fields[field].get(key)
            if prior is not None:
                raise ValueError(
                    f"cohort roster duplicate {field} {value!r} for miners {prior!r} and {miner_id!r}"
                )
            seen_fields[field][key] = miner_id

        operator = str(miner["operator"]).strip()
        operator_key = operator.casefold()
        if operator_key in seen_operators:
            raise ValueError(
                f"operator {operator!r} has multiple weight-bearing seats "
                f"({seen_operators[operator_key]!r}, {miner_id!r}); admit only one"
            )
        seen_operators[operator_key] = miner_id


def preview(now: datetime) -> dict:
    """Side-effect-free activation plan: what would be opened and when it must finish."""
    waves = []
    total = 0
    for wave in calendar():
        rounds = []
        for spec in wave["rounds"]:
            deadline = spec["response_deadline"]
            rounds.append({
                "round_id": spec["round_id"],
                "species": spec["species"],
                "subject_uid": spec["subject_uid"],
                "response_deadline": deadline.isoformat(),
                "expired": now >= deadline,
            })
            total += 1
        waves.append({"day": wave["day"], "rounds": rounds})
    expired = sum(1 for wave in waves for row in wave["rounds"] if row["expired"])
    return {
        "status": "preview",
        "round_count": total,
        "expired_rounds": expired,
        "incentive_version": INCENTIVE_V05,
        "estimated_anchor_fees_tao": round((total - expired) * ESTIMATED_ANCHOR_FEE_TAO, 4),
        "channels": f"{CHANNEL_BASE}..{CHANNEL_BASE + total - expired - 1}",
        "miners": str(MINERS_SOURCE),
        "waves": waves,
    }


def _write_plan(completed: dict[str, list[dict]], plan_path: Path, *, resume: bool = False) -> dict:
    """Write the cohort wave plan from completed rounds, keyed by holdout day."""
    waves = []
    for day, rows in sorted(completed.items()):
        if not rows:
            continue
        waves.append({
            "id": f"cohort-{day}",
            "source": "../../submission/cohort-jan2027",
            "miners": MINERS_NAME,
            "holdout_day": day,
            "weather": "open-meteo-reference-coordinates",
            "incentive_version": INCENTIVE_V05,
            "rounds": {row["round_id"]: row["pretruth_sha256"] for row in sorted(rows, key=lambda r: r["round_id"])},
        })
    if not waves:
        raise ValueError("no completed rounds; refusing to write an empty plan")
    if plan_path.exists():
        if not resume:
            raise ValueError(f"plan already exists: {plan_path}")
        # Resume may extend the plan, never change it: every pin already written
        # must reappear with an identical hash, or the evidence root has been
        # tampered with and the operator must reconcile by hand.
        new_pins: dict[str, str] = {}
        for wave in waves:
            new_pins.update(wave["rounds"])
        try:
            existing = json.loads(plan_path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"existing plan is unreadable; refusing to overwrite: {exc}") from exc
        for wave in existing:
            for round_id, pin in wave.get("rounds", {}).items():
                if new_pins.get(round_id) != pin:
                    raise ValueError(
                        f"existing plan pin for {round_id} is missing or differs in the resumed batch; "
                        "refusing to rewrite — inspect the evidence root manually"
                    )
    plan_path.write_text(json.dumps(waves, indent=2) + "\n")
    return {"waves": len(waves), "rounds": sum(len(w["rounds"]) for w in waves), "plan": str(plan_path)}


def _round_evidence_state(round_dir: Path) -> str:
    """Classify a round directory for resume: absent/open/collected/complete/inconsistent.

    Classification trusts file presence plus internal consistency, never just
    the presence of files: a corrupt or contradicting directory lands in
    ``inconsistent`` so the batch stops for manual inspection rather than
    trampling half-written evidence.
    """
    round_file = round_dir / "round.json"
    if not round_file.is_file():
        return "absent"
    try:
        state = json.loads(round_file.read_text())
    except (OSError, json.JSONDecodeError):
        return "inconsistent"
    pretruth = round_dir / "pretruth.json"
    anchor = round_dir / "chain-anchor.json"
    if not pretruth.is_file():
        return "open" if state.get("status") == "open" else "inconsistent"
    try:
        json.loads(pretruth.read_text())
    except (OSError, json.JSONDecodeError):
        return "inconsistent"
    recorded = (state.get("pretruth") or {}).get("sha256")
    if recorded and recorded != sha256_file(pretruth):
        return "inconsistent"
    if not (round_dir / "pretruth.json.ots").is_file():
        return "inconsistent"
    if not anchor.is_file():
        return "collected"
    try:
        anchor_state = json.loads(anchor.read_text())
    except (OSError, json.JSONDecodeError):
        return "inconsistent"
    if anchor_state.get("status") in {"submitted", "already_present"}:
        artifact_matches = (
            anchor_state.get("pretruth_sha256") == sha256_file(pretruth)
            and anchor_state.get("readback_matches_pretruth_sha256") is True
        )
        return "complete" if artifact_matches else "inconsistent"
    return "collected"


def activate(
    *,
    root: Path = COHORT_ROOT,
    plan_path: Path = PLAN_PATH,
    miners_path: Path = MINERS_SOURCE,
    channel_base: int = CHANNEL_BASE,
    netuid: int = NETUID,
    wallet: str = "aeroloop-test-owner",
    validator_hotkey: str = "owner",
    wallet_path: str = "~/.bittensor/wallets",
    timeout: float = 10.0,
    resume: bool = False,
) -> dict:
    """Open, collect and anchor every cohort round in one operator session.

    Rounds are processed in deadline order; if a deadline expires mid-batch,
    remaining rounds are abandoned and the plan is finalized from whatever is
    complete, so a partial cohort stays consistent. Never overwrites existing
    evidence: refuses to start if the cohort root or plan already exists.

    With ``resume`` a previously interrupted batch may continue: completed
    rounds are verified and skipped, half-finished rounds pick up at the step
    they reached, and corrupt or contradicting evidence stops the batch for
    manual inspection. The pinned roster must match the first run byte-for-byte
    and the rewritten plan may only grow — existing pins can never change.
    """
    root = Path(root)
    plan_path = Path(plan_path)
    if not resume and root.exists() and any(root.iterdir()):
        raise ValueError(f"cohort root is not empty: {root}; inspect before continuing")
    if root.resolve() != root or plan_path.resolve() != plan_path:
        raise ValueError("refusing symlinked cohort paths")
    if plan_path.exists() and not resume:
        raise ValueError(f"plan already exists: {plan_path}")

    miners = load_miner_config(str(miners_path))
    if not miners:
        raise ValueError("empty miner roster")
    validate_cohort_roster(miners)
    header_factories = _build_header_factories(wallet, validator_hotkey, wallet_path, miners)

    root.mkdir(parents=True, exist_ok=True)
    pinned_roster = root / MINERS_NAME
    if pinned_roster.exists():
        if pinned_roster.read_bytes() != Path(miners_path).read_bytes():
            raise ValueError(
                f"pinned roster {pinned_roster} differs from {miners_path}; "
                "the cohort evidence binds one roster — reconcile manually rather than switching miners mid-cohort"
            )
    else:
        shutil.copyfile(miners_path, pinned_roster)

    specs = []
    for wave in calendar():
        for spec in wave["rounds"]:
            specs.append((wave["day"], spec))
    specs.sort(key=lambda item: item[1]["response_deadline"])

    completed: dict[str, list[dict]] = {}
    errors = []
    expired = []
    skipped = []
    for index, (day, spec) in enumerate(specs):
        round_dir = root / spec["round_id"]
        evidence_state = _round_evidence_state(round_dir) if resume else "absent"
        if evidence_state == "complete":
            # Already anchored in an earlier session: the pin is reproducible
            # from the frozen evidence, so the rewritten plan covers this round
            # without re-running any network or chain work.
            completed.setdefault(day, []).append({
                "round_id": spec["round_id"],
                "pretruth_sha256": sha256_file(round_dir / "pretruth.json"),
            })
            skipped.append(spec["round_id"])
            continue
        if utcnow() >= spec["response_deadline"]:
            expired.append(spec["round_id"])
            continue
        try:
            if evidence_state == "inconsistent":
                raise ValueError(
                    "round evidence is corrupt or contradicts itself; refusing to trample it — inspect manually"
                )
            if evidence_state == "absent":
                asyncio.run(open_round(round_dir, **spec))
            if evidence_state in {"absent", "open"}:
                collect_responses(
                    round_dir,
                    miners,
                    header_factories=header_factories,
                    timeout=timeout,
                    use_ots=True,
                    verify_chain_axons=True,
                    netuid=netuid,
                    wallet=wallet,
                    validator_hotkey=validator_hotkey,
                    wallet_path=wallet_path,
                )
            artifact = anchor_pretruth_to_channel(
                round_dir,
                netuid=netuid,
                channel=channel_base + index,
                wallet=wallet,
                validator_hotkey=validator_hotkey,
                wallet_path=wallet_path,
                submit=True,
            )
            if artifact.get("status") not in {"submitted", "already_present"}:
                raise ValueError(f"anchor not submitted or verified present: {artifact.get('status')}")
            missing = [name for name in REQUIRED_FILES if not (round_dir / name).is_file()]
            if missing:
                raise ValueError(f"missing evidence files after anchoring: {missing}")
            completed.setdefault(day, []).append({
                "round_id": spec["round_id"],
                "pretruth_sha256": sha256_file(round_dir / "pretruth.json"),
            })
        except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
            errors.append({"round_id": spec["round_id"], "error": str(exc)})
            break

    result = {
        "status": "error" if errors or expired else "activated",
        "completed_rounds": sum(len(rows) for rows in completed.values()),
        "expired_rounds": expired,
        "errors": errors,
        "incentive_version": INCENTIVE_V05,
    }
    if skipped:
        result["resumed_rounds_skipped"] = len(skipped)
    if completed:
        result["plan"] = _write_plan(completed, plan_path, resume=resume)
    if errors:
        result["note"] = "batch stopped early; plan covers completed rounds only"
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="show the batch plan without side effects")
    mode.add_argument("--submit", action="store_true",
                      help="open, collect and anchor all rounds; writes evidence and the wave plan")
    parser.add_argument("--wallet", default="aeroloop-test-owner")
    parser.add_argument("--validator-hotkey", default="owner")
    parser.add_argument("--wallet-path", default="~/.bittensor/wallets")
    parser.add_argument("--miners-path", default=str(MINERS_SOURCE),
                        help="miner roster JSON; defaults to backend/miners-cohort.json")
    parser.add_argument("--resume", action="store_true",
                        help="continue an interrupted batch: verified-complete rounds are skipped, "
                             "half-finished rounds pick up where they stopped, corrupt evidence stops the batch")
    args = parser.parse_args(argv)

    def emit(document: dict, code: int) -> int:
        print(json.dumps(document, indent=2, default=str))
        return code

    if args.preview:
        return emit(preview(datetime.now(timezone.utc)), 0)
    try:
        result = activate(
            wallet=args.wallet,
            validator_hotkey=args.validator_hotkey,
            wallet_path=args.wallet_path,
            miners_path=Path(args.miners_path),
            resume=args.resume,
        )
    except (OSError, ValueError, RuntimeError, TypeError, KeyError) as exc:
        return emit({"status": "error", "error": str(exc)}, 1)
    return emit(result, 1 if result["status"] == "error" else 0)


if __name__ == "__main__":
    sys.exit(main())
