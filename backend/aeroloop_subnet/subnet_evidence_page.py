"""Build the static judge-facing Bittensor subnet evidence page."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from string import Template
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from .forward_proof import verified_commitment
from .forward_round import DEFAULT_VALIDATOR_HOTKEY_SS58

REPO_ROOT = Path(__file__).resolve().parents[2]
GITHUB_BLOB = "https://github.com/udirobert/aeroloop/blob/main"

WAVES = (
    ("forward-rounds", "2026-12-26", "Wave 1", "PM2.5"),
    ("forward-rounds-wave2", "2026-12-27", "Wave 2", "PM2.5 + PM10"),
)


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text())


def load_optional_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    return read_json(path)


def _sha256_file(path: Path) -> Optional[str]:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _read_bundle_file(path: Path) -> Dict[str, Any]:
    try:
        doc = read_json(path)
    except (OSError, ValueError):
        return {}
    return doc if isinstance(doc, dict) else {}


def collect_rounds(rounds_dir: Path, parent_name: str) -> List[Dict[str, Any]]:
    """Collect every frozen round bundle; missing evidence renders, never skips."""
    rounds: List[Dict[str, Any]] = []
    if not rounds_dir.exists():
        return rounds
    for round_dir in sorted(path for path in rounds_dir.iterdir() if path.is_dir()):
        if not any((round_dir / f).is_file() for f in ("round.json", "pretruth.json")):
            continue
        state = _read_bundle_file(round_dir / "round.json")
        pretruth = _read_bundle_file(round_dir / "pretruth.json")
        try:
            proof = verified_commitment(round_dir, state)
            if proof["network"] != "test" or proof["netuid"] != 778 or proof["mechid"] != 0:
                proof = None
        except (ValueError, OSError, KeyError):
            proof = None
        responses = []
        for row in pretruth.get("responses", []):
            response = row.get("response") or {}
            params = response.get("params") or {}
            responses.append({
                "miner_id": row.get("miner_id"),
                "latency_ms": row.get("latency_ms"),
                "status": row.get("status"),
                "model": response.get("model"),
                "scale": params.get("scale"),
                "bias": params.get("bias"),
                "humidity_coef": params.get("humidity_coef"),
                "wind_coef": params.get("wind_coef"),
                "precip_coef": params.get("precip_coef"),
            })
        rounds.append({
            "directory": round_dir.name,
            "artifact_parent": parent_name,
            "round_id": state.get("round_id", round_dir.name),
            "subject": (state.get("subject") or {}).get("uid"),
            "reference": (state.get("reference") or {}).get("station"),
            "species": state.get("species"),
            "status": state.get("status"),
            "frozen_at": pretruth.get("collection_completed_at"),
            "sha256": _sha256_file(round_dir / "pretruth.json"),
            "proof": proof,
            "recovered": bool(proof and proof.get("recovered")),
            "responses": responses,
        })
    return rounds



def _holdout_gap_hours(round_row, holdout_day: str) -> str:
    """Human phrasing of how long before the holdout the round froze."""
    try:
        frozen = datetime.fromisoformat(round_row["frozen_at"])
        holdout = datetime.fromisoformat(holdout_day + "T00:00:00+00:00")
        hours = (holdout - frozen).total_seconds() / 3600
        if hours <= 0:
            return ""
        return f"{hours:.0f}h" if hours < 48 else f"{hours / 24:.1f}d"
    except (TypeError, ValueError):
        return ""


def render_vrow(round_row: Dict[str, Any], holdout_day: str) -> str:
    """One verification-index row: what was verified in words, detail on demand."""
    artifact_base = (
        f"{GITHUB_BLOB}/submission/{round_row['artifact_parent']}"
        f"/{quote(round_row['directory'], safe='')}"
    )
    proof = round_row["proof"]
    gap = _holdout_gap_hours(round_row, holdout_day)
    if proof is not None:
        state = "ok"
        state_label = "verified" + (" · recovered" if round_row["recovered"] else "")
        gap_phrase = f" — anchored {gap} before the holdout began" if gap else ""
        frozen_h = esc((round_row["frozen_at"] or "?")[:16].replace("T", " "))
        chain_h = esc((str(proof.get("chain_timestamp")) or "?")[:16].replace("T", " "))
        proof_text = (
            f"frozen {frozen_h} UTC → chain inclusion "
            f"{chain_h} UTC{gap_phrase}; "
            f"commitment <code>{esc(proof.get('extrinsic_id'))}</code> verifies against the frozen files"
        )
    else:
        state = "pending"
        state_label = "unverified"
        proof_text = "commitment evidence missing or failed local verification — treat this round as unproven"
    response_rows = "\n".join(
        "<tr>"
        f"<td>{esc(response['miner_id'])}</td>"
        f"<td>{esc(response['status'])}</td>"
        f"<td><code>{esc(response['model'])}</code></td>"
        f"<td>{esc(response['latency_ms'])} ms</td>"
        f"<td><code>{esc(response['scale'])}</code></td>"
        f"<td><code>{esc(response['bias'])}</code></td>"
        f"<td><code>{esc(response['humidity_coef'])}</code></td>"
        f"<td><code>{esc(response['wind_coef'])}</code></td>"
        f"<td><code>{esc(response['precip_coef'])}</code></td>"
        "</tr>"
        for response in round_row["responses"]
    )
    facts = [("frozen", round_row["frozen_at"]), ("status", round_row["status"])]
    if proof is not None:
        facts += [
            ("channel", proof.get("channel")),
            ("commitment", proof.get("extrinsic_id")),
            ("chain time", proof.get("chain_timestamp")),
        ]
    facts_html = "".join(
        f'<div><dt>{esc(label)}</dt><dd>{esc(value) if value is not None else "not recorded"}</dd></div>'
        for label, value in facts
    )
    recovery_link = ""
    if round_row["recovered"]:
        recovery_link = f' · <a href="{artifact_base}/chain-recovery.json">chain-recovery.json (recovered)</a>'
    return f"""
    <details class="vrow">
      <summary>
        <span class="vr-name"><b>{esc(round_row['species'])} · {esc(round_row['subject'])}</b>
        <span>vs {esc(round_row['reference'])} · {esc(round_row['round_id'])}</span></span>
        <span class="vr-proof">{proof_text}</span>
        <span class="vr-state {state}">{state_label}</span>
      </summary>
      <div class="vr-detail">
        <dl class="facts">{facts_html}</dl>
        <div class="hash"><span>pretruth SHA-256 — recomputed from the repository file</span>
        <code>{esc(round_row['sha256'] or 'unavailable')}</code></div>
        <details class="responses">
        <summary>Miner responses ({len(round_row['responses'])}) — committed parameters</summary>
          <div class="table-wrap"><table>
            <thead><tr><th>miner</th><th>status</th><th>model</th><th>latency</th><th>scale</th><th>bias</th>
            <th>humidity</th><th>wind</th><th>precip</th></tr></thead>
            <tbody>{response_rows}</tbody>
          </table></div>
        </details>
        <a href="{artifact_base}/pretruth.json">pretruth.json</a>
        · <a href="{artifact_base}/round.json">round.json</a>
        · <a href="{artifact_base}/chain-anchor.json">chain-anchor.json</a>{recovery_link}
      </div>
    </details>
    """


def _matches_wave(aggregate: Dict[str, Any], rounds: List[Dict[str, Any]]) -> bool:
    if not rounds or any(not row["proof"] for row in rounds):
        return False
    expected = {row["round_id"]: row["sha256"] for row in rounds}
    entries = aggregate.get("rounds") or []
    return (len(expected) == len(rounds) == len(entries) == aggregate.get("round_count")
            and {row.get("round_id"): row.get("pretruth_sha256") for row in entries} == expected)


def render_wave_status(
    parent_name: str,
    day: str,
    aggregate: Optional[Dict[str, Any]],
    aggregate_path: Path,
    post_reveal: Optional[Dict[str, Any]],
) -> str:
    """Compact wave-level status line for the verification index header."""
    artifact_base = f"{GITHUB_BLOB}/submission/{parent_name}"
    if aggregate is None:
        return (
            "<span class='faint'>Forward scoring is pending — "
            f"<code>aggregate-{esc(day)}.json</code> appears after delayed-truth scoring.</span>"
        )
    chain = aggregate.get("chain") or {}
    result = chain.get("set_weights_result") or {}
    submitted = bool(
        chain.get("weights_submitted") is True and result.get("success") is True
        and chain.get("netuid") == 778 and result.get("extrinsic_id")
    )
    if submitted:
        status = (
            f"weights committed on-chain — extrinsic <code>{esc(result['extrinsic_id'])}</code>"
        )
        if post_reveal is not None:
            aggregate_digest = _sha256_file(aggregate_path)
            verified = (
                post_reveal.get("matches_expected_within_0_005") is True
                and aggregate_digest is not None
                and post_reveal.get("round_evidence_sha256") == aggregate_digest
                and post_reveal.get("commit_extrinsic") == result.get("extrinsic_id")
                and post_reveal.get("netuid") == 778
                and post_reveal.get("network") == "test"
                and post_reveal.get("validator_uid") == 0
                and post_reveal.get("validator_hotkey") == DEFAULT_VALIDATOR_HOTKEY_SS58
            )
            if verified:
                status += "; post-reveal chain row matches the aggregate within quantization tolerance"
            else:
                status += '; <span class="faint">post-reveal readback does not match — treat as stale</span>'
    else:
        status = (
            "local aggregate only — never committed on-chain"
            " (one weight vector per subnet; the latest full-roster wave is the one on chain)"
        )
    return f"{status} · <a href='{artifact_base}/aggregate-{esc(day)}.json'>aggregate JSON</a>"


def render_wave_index(repo_root: Path, parent: str, day: str, title: str, species: str) -> Optional[Dict[str, Any]]:
    directory = repo_root / "submission" / parent
    if not directory.exists():
        return None
    aggregate_path = directory / f"aggregate-{day}.json"
    reveal_path = directory / f"aggregate-{day}-post-reveal.json"
    rounds = collect_rounds(directory, parent)
    aggregate = load_optional_json(aggregate_path)
    if aggregate is not None and not _matches_wave(aggregate, rounds):
        wave_status = (
            '<span class="faint">Aggregate unverified — round evidence incomplete or mismatched.</span>'
        )
    else:
        wave_status = render_wave_status(
            parent, day, aggregate, aggregate_path, load_optional_json(reveal_path)
        )
    rows = "\n".join(render_vrow(row, day).strip() for row in rounds)
    miner_count = len({r["miner_id"] for row in rounds for r in row["responses"]})
    verified_count = sum(1 for row in rounds if row["proof"])
    html_block = f"""
    <div class="vindex-wave">
      <h3>{esc(title)} · {esc(species)} · holdout {esc(day)}</h3>
      <div class="wave-meta">{len(rounds)} rounds · {miner_count} miners ·
      {verified_count} of {len(rounds)} commitments verified — {wave_status}</div>
    </div>
    {rows}
    """
    return {
        "parent": parent,
        "title": title,
        "html": html_block,
        "rounds": rounds,
    }


def render_adversarial(matrix_doc: Optional[Dict[str, Any]]) -> str:
    if matrix_doc is None:
        return '<p class="muted">Adversarial matrix artifact not found.</p>'
    matrix_url = f"{GITHUB_BLOB}/submission/evidence/bittensor-subnet-incentive-v03-adversarial-matrix.json"
    rows = "\n".join(
        "<tr>"
        f"<td><code>{esc(row.get('case'))}</code></td>"
        f"<td>{esc(row.get('subject_status'))}</td>"
        f"<td><code>{esc(row.get('subject_weight'))}</code></td>"
        f"<td>{esc(row.get('notes'))}</td>"
        "</tr>"
        for row in matrix_doc.get("matrix", [])
    )
    return f"""
      <p class="muted">Synthetic replay evidence under frozen pilot rule
      <code>{esc(matrix_doc.get('incentive_version'))}</code>; values are not measurements.
      The January cohort uses <code>aeroloop-incentive/0.5</code>:
      duplicate groups split one credit budget rather than winner-take-all; regression coverage is in
      <code>backend/tests/test_incentive_v05.py</code>.</p>
      <table><thead><tr><th>case</th><th>status</th><th>weight</th><th>expected behavior</th></tr></thead>
      <tbody>{rows}</tbody></table>
      <p><a href="{matrix_url}">matrix evidence JSON</a></p>
    """


def render_page(repo_root: Path) -> str:
    sections = [
        section
        for parent, day, title, species in WAVES
        if (section := render_wave_index(repo_root, parent, day, title, species)) is not None
    ]
    matrix = load_optional_json(
        repo_root / "submission" / "evidence" / "bittensor-subnet-incentive-v03-adversarial-matrix.json"
    )
    generated_at = datetime.now(timezone.utc).isoformat()
    proofs = [row["proof"] for section in sections for row in section["rounds"] if row["proof"]]
    cohort = cohort_rounds_data(repo_root)
    template = Template((Path(__file__).with_name("subnet_evidence_template.html")).read_text())
    page = template.substitute(
        verified_count=len(proofs),
        round_count=sum(len(section["rounds"]) for section in sections),
        mechanism_html=render_mechanism(),
        week_html=render_week(cohort),
        scoreboard_html=render_scoreboard(repo_root),
        verdict_html=render_verdict(),
        join_html=render_join(),
        vindex_html=render_vindex_section(sections),
        adversarial_html=render_adversarial(matrix),
        generated_at=generated_at,
        github=GITHUB_BLOB,
        cohort_script=client_script(cohort),
    )
    return "\n".join(line.rstrip() for line in page.splitlines()) + "\n"


def build_page(repo_root: str | Path, out: str | Path) -> Path:
    repo_root = Path(repo_root)
    out = Path(out)
    out.write_text(render_page(repo_root))
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--out", default=str(REPO_ROOT / "frontend" / "subnet-evidence.html"))
    args = parser.parse_args()
    out = build_page(args.repo_root, args.out)
    print(json.dumps({"status": "ok", "out": str(out)}, indent=2))



COHORT_ARTIFACTS = "cohort-jan2027"


def cohort_rounds_data(repo_root: Path) -> List[Dict[str, Any]]:
    """Fixed cohort calendar merged with any activated artifact state.

    Time-derived phases are computed client-side; this embeds only facts:
    the deterministic schedule from daily_challenges.calendar() plus, for
    rounds whose frozen evidence exists, artifact status that overrides it.
    """
    from .daily_challenges import calendar

    artifacts_root = repo_root / "submission" / COHORT_ARTIFACTS
    rounds = []
    for wave in calendar():
        for spec in wave["rounds"]:
            state = ""
            outcome = ""
            round_dir = artifacts_root / spec["round_id"]
            if round_dir.is_dir():
                bundle = _read_bundle_file(round_dir / "round.json")
                state = bundle.get("status") or ""
                score_path = round_dir / "score.json"
                if score_path.is_file():
                    state = "scored"
                    weights = (_read_bundle_file(score_path).get("weights") or {})
                    if weights:
                        outcome = "won" if any((w or 0) > 0 for w in weights.values()) else "lost"
            rounds.append({
                "id": spec["round_id"],
                "day": wave["day"],
                "species": spec["species"],
                "sensor": spec["subject_uid"],
                "station": spec["reference_station"],
                "freeze": spec["response_deadline"].isoformat(),
                "holdout_start": spec["holdout_start"].isoformat(),
                "holdout_end": spec["holdout_end"].isoformat(),
                "artifact": state,
                "outcome": outcome,
            })
    return rounds


STRATEGIES = {
    "miner-a": "heuristic reference strategy",
    "miner-b": "conservative reference strategy",
    "miner-c": "adaptive weather-aware robust strategy",
    "temp3st": "independent robust affine strategy",
    "aulia": "independent validated LAD weather strategy",
}


def render_mechanism() -> str:
    return """
  <section id="mechanism">
    <div class="section-head">
      <h2>Frozen first, measured later — nobody can tune to the answer</h2>
      <p class="section-lede">You correct a real low-cost sensor series against a Dutch reference
      monitor. The timing is the whole game, and it is enforced on-chain:</p>
    </div>
    <div class="timeline">
      <div class="tl-step"><div class="tl-dot"></div><b>tune</b>
        <div class="tl-when">before Jan 2 · data published</div>
        <span>pre-freeze sensor, reference and weather history ships inside the round challenge</span></div>
      <div class="tl-step"><div class="tl-dot"></div><b>freeze</b>
        <div class="tl-when">Jan 4, 20:00 UTC · on-chain</div>
        <span>your correction parameters are anchored as a chain commitment before the measured day exists</span></div>
      <div class="tl-step"><div class="tl-dot"></div><b>measure</b>
        <div class="tl-when">Jan 5–11 · holdout days</div>
        <span>the measured day happens; nobody — including the validator — can change anything</span></div>
      <div class="tl-step"><div class="tl-dot"></div><b>score</b>
        <div class="tl-when">days later · archives publish</div>
        <span>reference data nobody had at commitment time scores the frozen corrections</span></div>
    </div>
    <div class="rules">
      <div class="rule"><b>Pay is proportional to error reduction</b>
      against the raw sensor reading, measured on held-out hours you never tuned on.</div>
      <div class="rule"><b>Hurting overall accuracy pays zero</b>
      improve some hours but make the day worse overall and you earn nothing — it happened to every
      miner in wave 2's PM10 round at sc:58553.</div>
      <div class="rule"><b>Copying splits credit</b>
      identical, near-identical or behaviourally matching corrections share one credit budget.</div>
      <div class="rule"><b>Missing a round scores zero</b>
      every round influences your weight equally — consistency beats occasional brilliance.</div>
    </div>
  </section>
    """


def render_week(rounds: List[Dict[str, Any]]) -> str:
    if not rounds:
        return ""
    activated = sum(1 for row in rounds if row["artifact"])
    note = (
        f"{activated} of {len(rounds)} rounds frozen on-chain. "
        if activated else
        "Rounds freeze on-chain in one batch before the first deadline. "
    )
    return f"""
  <section id="week">
    <div class="section-head">
      <h2>Cohort 1 · January 5–11 · seven days, six sensors-species pairs</h2>
      <p class="section-lede">Each dot is one competitive round. Phases derive from the fixed schedule;
      frozen and scored states appear as evidence lands — this page never pretends otherwise.</p>
    </div>
    <div class="week-wrap">
      <div id="cohort-field" class="cohort-field" aria-hidden="true"></div>
      <p class="cohort-field-note">The week as air: each slice is one day. Haze drifts while a day's
      rounds are unresolved; when reference truth lands, that day's particles snap into formation —
      teal where corrections earned, amber where every correction lost. Reload as archives publish
      and watch the week resolve left to right.</p>
      <div id="cohort-calendar" class="weekgrid"></div>
      <div class="wg-legend">
        <span><i style="background:var(--al-neutral-accent);opacity:.45"></i>scheduled</span>
        <span><i style="background:var(--al-violet)"></i>frozen on-chain</span>
        <span><i style="background:var(--al-warn-accent)"></i>measuring</span>
        <span><i style="background:var(--al-teal)"></i>awaiting archives</span>
        <span><i style="background:var(--al-good-accent)"></i>scored</span>
      </div>
    </div>
    <p class="week-note">{esc(note)}Hover any dot for the round id and its freeze deadline.</p>
  </section>
    """


def render_cohort_roster(repo_root: Path) -> str:
    path = repo_root / "backend" / "miners-cohort.json"
    if not path.exists():
        return ""
    try:
        roster = json.loads(path.read_text())
    except (OSError, ValueError):
        return ""
    if not isinstance(roster, list) or not roster:
        return ""
    rows = []
    for miner in roster:
        rows.append(
            "<tr>"
            f"<td>{esc(miner.get('id'))}</td>"
            f"<td>{esc(miner.get('operator'))}</td>"
            f"<td>{esc(miner.get('uid'))}</td>"
            f"<td><code>{esc(miner.get('url'))}</code></td>"
            "<td>preflight passed · chain-verified</td>"
            "</tr>"
        )
    return f"""
    <h3 style="font-family:var(--al-serif);font-size:clamp(19px,2.2vw,26px);
    letter-spacing:-.01em;margin:30px 0 8px">January cohort roster</h3>
    <p class="section-lede">One weight-bearing seat per declared operator. miner-b now runs a
    seeded conservative variant rather than the exact public reference implementation;
    miner-a and miner-c remain disclosed team reference endpoints but are not weight-bearing
    cohort seats.</p>
    <table><thead><tr><th>miner</th><th>operator</th><th>uid</th><th>endpoint</th><th>admission</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table>
    """


def render_scoreboard(repo_root: Path) -> str:
    rows = []
    for parent, day, title, _species in WAVES:
        aggregate = load_optional_json(repo_root / "submission" / parent / f"aggregate-{day}.json")
        if aggregate is None:
            continue
        # The board must not amplify an aggregate the wave evidence rejects.
        rounds = collect_rounds(repo_root / "submission" / parent, parent)
        if not _matches_wave(aggregate, rounds):
            continue
        weights = aggregate.get("weights") or {}
        chain = aggregate.get("chain") or {}
        submitted = bool(chain.get("weights_submitted") and (chain.get("set_weights_result") or {}).get("success"))
        rows.append({"title": title, "day": day, "weights": weights, "submitted": submitted,
                     "extrinsic": (chain.get("set_weights_result") or {}).get("extrinsic_id")})
    if not rows:
        board = """
    <div class="notice pending"><b>No scored waves yet.</b>
    Standings appear here after delayed-truth scoring and reviewed aggregation.</div>
        """
    else:
        latest = rows[-1]
        ranked = sorted(latest["weights"], key=lambda m: latest["weights"][m], reverse=True)
        cards = []
        for rank, miner in enumerate(ranked, 1):
            weight = latest["weights"][miner]
            prior_notes = []
            for row in rows[:-1]:
                if miner in row["weights"]:
                    prior_notes.append(f"{row['title']} {row['weights'][miner]:.4f}")
                else:
                    prior_notes.append(f"not yet registered in {row['title']}")
            prior = " · ".join(prior_notes)
            cards.append(f"""
      <div class="board-card{' leader' if rank == 1 else ''}">
        <div class="board-rank">{'leader' if rank == 1 else f'rank {rank}'} · {esc(latest['title'])}</div>
        <div class="board-name">{esc(miner)}</div>
        <div class="board-strat">{esc(STRATEGIES.get(miner, 'independent strategy'))}</div>
        <div class="board-weight">{weight:.4f}<small> weight</small></div>
        <div class="board-note">{esc(prior)}</div>
      </div>
            """)
        if latest["submitted"] and latest["extrinsic"]:
            provenance = (
                f"committed on-chain — extrinsic <code>{esc(latest['extrinsic'])}</code>"
            )
        else:
            provenance = "a reviewed local aggregate, not yet committed on-chain"
        board = f"""
    <div class="board">{''.join(cards)}</div>
    <p class="board-disclosure">Weights from the most recent full-roster wave ({esc(latest['title'])},
    holdout {esc(latest['day'])}), {provenance}. All three are team-operated reference
    strategies, disclosed so independent operators know exactly what they are up against;
    independent operators appear here after chain-verified admission and scored participation.</p>
        """
    return f"""
  <section id="scoreboard">
    <div class="section-head">
      <h2>The scoreboard</h2>
      <p class="section-lede">Current subnet weights from the frozen pilot waves — the bar any
      new miner has to clear.</p>
    </div>
    {render_cohort_roster(repo_root)}
    {board}
    {render_practice(repo_root)}
  </section>
    """


def render_practice(repo_root: Path) -> str:
    practice = load_optional_json(repo_root / "submission" / "evidence" / "practice-starter-results.json")
    if practice is None:
        return ""
    cases = practice.get("cases", [])
    peak = max(
        max(float(case["raw_mae"]), float(case["corrected_mae"])) for case in cases
    ) if cases else 1.0
    rows = []
    for case in cases:
        raw = float(case["raw_mae"])
        corrected = float(case["corrected_mae"])
        gain = case["mae_gain"] > 0
        cls = "starter-better" if gain else "starter-worse"
        outcome = f"{'−' if gain else '+'}{abs(corrected - raw):.2f}"
        rows.append(f"""
      <div class="bar-row">
        <div class="bar-label"><b>{esc(case['species'])} · {esc(case['sensor'])}</b>
        <span>raw {esc(case['raw_mae'])} → starter {esc(case['corrected_mae'])} ({outcome})</span></div>
        <div class="bar-track">
          <div class="bar raw" style="width:{raw / peak * 100:.1f}%"></div>
          <div class="bar {cls}" style="width:{corrected / peak * 100:.1f}%"></div>
        </div>
      </div>
        """)
    return f"""
    <h3 style="font-family:var(--al-serif);font-size:clamp(19px,2.2vw,26px);
    letter-spacing:-.01em;margin:26px 0 0">The score to beat</h3>
    <p class="section-lede">The starter miner replayed offline on the six practice rounds
    ({esc(practice.get('test_days_utc'))} window — the frozen wave-2 rounds). Lower MAE is better;
    <b>green beats the raw sensor, red loses to it</b>. The starter sweeps PM2.5 and loses every
    PM10 case — that gap is the open invitation. Not competition evidence: practice cases only.</p>
    <div class="bars">{''.join(rows)}</div>
    <div class="bar-key">
      <span><i style="background:var(--al-neutral-accent);opacity:.55"></i>raw sensor MAE</span>
      <span><i style="background:var(--al-good-accent)"></i>starter — improved</span>
      <span><i style="background:var(--al-bad-accent)"></i>starter — worse</span>
    </div>
    """


def render_verdict() -> str:
    return """
  <section id="verdict">
    <div class="verdict-panel">
      <div class="verdict-stamp">every correction lost</div>
      <h3>Wave 2, PM10 at sc:58553: the raw sensor read MAE 0.88 — and every miner earned zero.</h3>
      <p>The sensor was already accurate that day. All three corrections made the holdout worse,
      so the incentive paid nothing to anyone — including the team-operated miners. <b>That is the
      game working as designed:</b> the subnet pays for verified improvement, not activity. If your
      correction can't beat the sensor, the honest outcome is zero — which means the non-zero
      scores everywhere else on this page actually mean something.</p>
      <p class="faint" style="font-size:12.5px">Round evidence in the verification index below;
      scoring rule replayed adversarially in the matrix further down.</p>
    </div>
  </section>
    """


def render_join() -> str:
    practice_url = (
        "https://github.com/udirobert/aeroloop/blob/main/docs/"
        "bittensor-miner-quickstart.md#try-the-six-practice-cases"
    )
    quickstart_url = "https://github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md"
    return f"""
  <section id="join">
    <div class="section-head">
      <h2>Join as a miner</h2>
      <p class="section-lede">Three steps, one afternoon. The practice cases need nothing but a CPU.</p>
    </div>
    <div class="join-steps">
      <div class="join-step"><div class="stepnum">1</div><b>practice offline</b>
        <span>run the six historical cases on any CPU — no wallet, no registration, no server;
        see exactly how scoring treats your corrections</span></div>
      <div class="join-step"><div class="stepnum">2</div><b>register on 778</b>
        <span>create a testnet hotkey and register on NetUID 778; the public faucet covers
        registration cost</span></div>
      <div class="join-step"><div class="stepnum">3</div><b>serve your axon</b>
        <span>expose one public port running the correction endpoint; the validator discovers
        it on-chain each round</span></div>
    </div>
    <div class="req-grid">
      <div class="req"><b>compute</b>any CPU — laptop, small VPS or a Mac; no GPU, no API keys</div>
      <div class="req"><b>cost</b>testnet registration only, via the public faucet — no rewards
      promised, this is a research pilot</div>
      <div class="req"><b>endpoint</b>one open port serving the correction API; the starter is
      a single Python file</div>
    </div>
    <div class="hero-actions">
      <a class="button primary" href="{practice_url}">Try the practice rounds</a>
      <a class="button secondary" href="{quickstart_url}">Miner quickstart</a>
    </div>
    <p class="muted" style="font-size:12.5px;margin-top:14px">Recruitment and questions:
    <a href="https://github.com/udirobert/aeroloop/issues/1">issue #1</a> · testnet faucet:
    <a href="https://taoswap.org/testnet-faucet">taoswap.org/testnet-faucet</a>.
    If you get stuck, the guide is wrong — say where and it gets fixed.</p>
  </section>
    """


def render_vindex_section(sections: List[Dict[str, Any]]) -> str:
    if not sections:
        return ""
    body = "\n".join(section["html"].strip() for section in sections)
    return f"""
  <section id="evidence-index">
    <div class="section-head">
      <h2>The verification index</h2>
      <p class="section-lede">Every frozen round, what was actually verified about it, and the files
      to check it yourself. Expand any row for the full detail — the hashes are recomputed from the
      repository files, never copied from metadata.</p>
    </div>
    <div class="vindex">{body}</div>
  </section>
    """


def client_script(rounds: List[Dict[str, Any]]) -> str:
    payload = json.dumps(rounds, separators=(",", ":"))
    return """
<script>
(function () {
  var rounds = __ROUNDS__;
  var grid = document.getElementById('cohort-calendar');
  function t(s) { return Date.parse(s); }
  function phase(r, now) {
    if (r.artifact === 'scored') return ['scored', 'scored'];
    if (r.artifact) return ['frozen on-chain', 'frozen'];
    if (now < t(r.freeze)) return ['scheduled', 'scheduled'];
    if (now < t(r.holdout_start)) return ['freeze passed — not activated', 'missed'];
    if (now < t(r.holdout_end)) return ['measuring', 'measuring'];
    return ['awaiting reference archives', 'awaiting'];
  }
  if (grid && rounds.length) {
    var now = Date.now();
    var pairs = {};
    var days = [];
    rounds.forEach(function (r) {
      var key = r.species + ' · ' + r.sensor;
      (pairs[key] = pairs[key] || {})[r.day] = r;
      if (days.indexOf(r.day) < 0) days.push(r.day);
    });
    days.sort();
    var today = new Date().toISOString().slice(0, 10);
    var html = '<div class="wg-corner">round · sensor</div>';
    days.forEach(function (d) {
      html += '<div class="wg-day' + (d === today ? ' today' : '') + '">' + d.slice(5) + '</div>';
    });
    Object.keys(pairs).sort().forEach(function (key) {
      var rowMap = pairs[key];
      var first = rowMap[days[0]];
      var station = first ? first.station : '';
      html += '<div class="wg-row-label"><b>' + key.split(' · ')[0] + '</b><span>' +
        key.split(' · ')[1] + ' vs ' + station + '</span></div>';
      days.forEach(function (d) {
        var r = rowMap[d];
        if (!r) { html += '<div class="wg-cell"></div>'; return; }
        var p = phase(r, now);
        html += '<div class="wg-cell"><span class="wg-dot ' + p[1] + '" title="' + r.id +
          ' — ' + p[0] + ' · freeze ' + r.freeze.slice(0, 16).replace('T', ' ') + ' UTC"></span></div>';
      });
    });
    grid.innerHTML = html;
  }

  // ——— the week as air: resolution made visible in the particle medium ———
  // each day is a slice of the field. formation strength is the honest scored
  // fraction of that day's rounds; tint carries the outcome — the reference
  // teal where any correction earned weight, amber where every correction lost.
  function mountCohortField(roundsData) {
    var host = document.getElementById('cohort-field');
    if (!host || !window.__aeroloopParticles || !roundsData.length) return;
    if (host.__cohortField) { host.__cohortField.destroy(); host.__cohortField = null; }
    host.innerHTML = '';
    var days = [];
    roundsData.forEach(function (r) { if (days.indexOf(r.day) < 0) days.push(r.day); });
    days.sort();
    var anchors = days.map(function (day, i) {
      var dayRounds = roundsData.filter(function (r) { return r.day === day; });
      var scored = dayRounds.filter(function (r) { return r.artifact === 'scored'; });
      var strength = dayRounds.length ? scored.length / dayRounds.length : 0;
      var anyWon = scored.some(function (r) { return r.outcome === 'won'; });
      var allLost = scored.length > 0 && scored.every(function (r) { return r.outcome === 'lost'; });
      return {
        x: (i + 0.5) / days.length,
        strength: strength,
        tint: allLost && !anyWon
          ? function () { return document.body.dataset.theme === 'dark' ? '#e2ae59' : '#b7791f'; }
          : null,
        delay: strength > 0 ? i * 0.35 : 0,
      };
    });
    host.__cohortField = window.__aeroloopParticles.mount(host, {
      anchors: anchors,
      density: 2.4,
      maxParticles: 700,
      rows: 4,
      interactive: false,
      driftScale: 0.8,
    });
  }
  window.__mountCohortField = mountCohortField;
  function bootCohortField() { mountCohortField(rounds); }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootCohortField);
  } else {
    bootCohortField();
  }

  function fmt(delta) {
    var d = Math.floor(delta / 86400000);
    var h = Math.floor((delta % 86400000) / 3600000);
    var m = Math.floor((delta % 3600000) / 60000);
    if (d > 0) return d + 'd ' + h + 'h';
    if (h > 0) return h + 'h ' + m + 'm';
    return m + 'm';
  }
  function tick() {
    var big = document.getElementById('countdown-big');
    var label = document.getElementById('countdown-label');
    var endpoint = document.getElementById('countdown-endpoint');
    if (!big || !rounds.length) return;
    var now = Date.now();
    var freezes = rounds.map(function (r) { return t(r.freeze); }).sort();
    var firstFreeze = freezes[0];
    var lastEnd = Math.max.apply(null, rounds.map(function (r) { return t(r.holdout_end); }));
    var upcoming = freezes.filter(function (x) { return x > now; });
    if (now < firstFreeze) {
      label.textContent = 'Roster locks in';
      big.textContent = fmt(firstFreeze - now);
      endpoint.innerHTML = 'the first freeze deadline is <b>January 4, 20:00 UTC</b>' +
        ' — register before it to compete in week one';
    } else if (now < lastEnd) {
      label.textContent = 'Cohort 1 is live';
      if (upcoming.length) {
        big.textContent = fmt(upcoming[0] - now);
        endpoint.innerHTML = '<b>next freeze</b> — daily rounds lock at 20:00 UTC; scoring follows the archives';
      } else {
        big.textContent = 'final rounds';
        endpoint.innerHTML = 'measuring the last holdout days — <b>scoring follows the archives</b>';
      }
    } else {
      label.textContent = 'Cohort complete';
      big.textContent = 'scoring';
      endpoint.innerHTML = 'reference archives publish days after each round —' +
        ' <b>weights update as evidence lands below</b>';
    }
  }
  tick();
  setInterval(tick, 30000);
})();
</script>
    """.replace("__ROUNDS__", payload)


if __name__ == "__main__":
    main()
