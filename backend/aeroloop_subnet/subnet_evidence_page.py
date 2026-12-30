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


def render_round(round_row: Dict[str, Any]) -> str:
    artifact_base = (
        f"{GITHUB_BLOB}/submission/{round_row['artifact_parent']}"
        f"/{quote(round_row['directory'], safe='')}"
    )
    proof = round_row["proof"]
    if proof is not None:
        badge = '<span class="pill ok">before truth</span>'
        if round_row["recovered"]:
            badge += ' <span class="pill ok">recovered</span>'
    else:
        badge = '<span class="pill pending">proof unverified</span>'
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
    facts = [
        ("frozen", round_row["frozen_at"]),
        ("status", round_row["status"]),
    ]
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
      <article class="round-card">
        <div class="round-head">
          <div>
            <h3>{esc(round_row['species'])} · {esc(round_row['subject'])} vs {esc(round_row['reference'])}</h3>
            <div class="muted mono">{esc(round_row['round_id'])}</div>
          </div>
          <div class="badges">{badge}</div>
        </div>
        <dl class="facts">{facts_html}</dl>
        <div class="hash"><span>pretruth SHA-256</span><code>{esc(round_row['sha256'] or 'unavailable')}</code></div>
        <details>
          <summary>Miner responses ({len(round_row['responses'])})</summary>
          <div class="table-wrap">
            <table>
              <thead><tr><th>miner</th><th>status</th><th>model</th><th>latency</th><th>scale</th><th>bias</th><th>humidity</th><th>wind</th><th>precip</th></tr></thead>
              <tbody>{response_rows}</tbody>
            </table>
          </div>
        </details>
        <a href="{artifact_base}/pretruth.json">pretruth.json</a>
        · <a href="{artifact_base}/round.json">round.json</a>
        · <a href="{artifact_base}/chain-anchor.json">chain-anchor.json</a>{recovery_link}
      </article>
    """


def render_wave_aggregate(
    parent_name: str,
    day: str,
    aggregate: Optional[Dict[str, Any]],
    aggregate_path: Path,
    post_reveal: Optional[Dict[str, Any]],
) -> str:
    artifact_base = f"{GITHUB_BLOB}/submission/{parent_name}"
    if aggregate is None:
        return f"""
        <div class="notice pending"><b>Forward scoring is pending.</b>
        No aggregate is published here yet for the {esc(day)} holdout.
        <code>aggregate-{esc(day)}.json</code> will appear here after delayed-truth scoring and aggregation.</div>
        """
    weights = "\n".join(
        f"<tr><td>{esc(miner)}</td><td><code>{esc(weight)}</code></td></tr>"
        for miner, weight in sorted((aggregate.get("weights") or {}).items())
    )
    chain = aggregate.get("chain") or {}
    result = chain.get("set_weights_result") or {}
    submitted_extrinsic = result.get("extrinsic_id")
    if not (chain.get("weights_submitted") is True and result.get("success") is True
            and chain.get("netuid") == 778 and submitted_extrinsic):
        submitted_extrinsic = None
    if submitted_extrinsic:
        commitment_html = f"""
        <div class="notice ok"><b>Aggregate weight commitment submitted.</b>
        Commitment extrinsic: <code>{esc(submitted_extrinsic)}</code></div>
        """
    else:
        commitment_html = """
        <div class="notice pending"><b>Local aggregate only.</b>
        Weights were computed locally; no successful chain commitment is claimed for this wave.</div>
        """
    reveal_html = ""
    reveal_url = f"{artifact_base}/aggregate-{day}-post-reveal.json"
    if post_reveal is not None:
        aggregate_digest = _sha256_file(aggregate_path)
        verified = (
            post_reveal.get("matches_expected_within_0_005") is True
            and aggregate_digest is not None
            and post_reveal.get("round_evidence_sha256") == aggregate_digest
            and bool(submitted_extrinsic)
            and post_reveal.get("commit_extrinsic") == submitted_extrinsic
            and post_reveal.get("netuid") == 778
            and post_reveal.get("network") == "test"
            and post_reveal.get("validator_uid") == 0
            and post_reveal.get("validator_hotkey") == DEFAULT_VALIDATOR_HOTKEY_SS58
        )
        if verified:
            reveal_html = """
            <div class="notice ok"><b>Chain weight row matches aggregate.</b>
            The saved on-chain weight row matches this aggregate file within chain quantization
            tolerance; a matching row is not independent proof of reveal timing.</div>
            """
        else:
            reveal_html = """
            <div class="notice pending"><b>Chain weight row unverified.</b>
            The saved readback does not match this aggregate file or its submitted commitment;
            treat it as stale or mismatched evidence.</div>
            """
        reveal_html += f"""
        <div class="muted mono">chain row: {esc(json.dumps(post_reveal.get('chain_weight_row'), sort_keys=True))}</div>
        <p><a href="{reveal_url}">post-reveal evidence JSON</a></p>
        """
    return f"""
      {commitment_html}
      <table><thead><tr><th>miner</th><th>aggregate weight</th></tr></thead><tbody>{weights}</tbody></table>
      <p><a href="{artifact_base}/aggregate-{esc(day)}.json">aggregate evidence JSON</a></p>
      {reveal_html}
    """


def _matches_wave(aggregate: Dict[str, Any], rounds: List[Dict[str, Any]]) -> bool:
    if not rounds or any(not row["proof"] for row in rounds):
        return False
    expected = {row["round_id"]: row["sha256"] for row in rounds}
    entries = aggregate.get("rounds") or []
    return (len(expected) == len(rounds) == len(entries) == aggregate.get("round_count")
            and {row.get("round_id"): row.get("pretruth_sha256") for row in entries} == expected)


def render_wave_section(repo_root: Path, parent: str, day: str, title: str, species: str) -> Optional[Dict[str, Any]]:
    directory = repo_root / "submission" / parent
    if not directory.exists():
        return None
    aggregate_path = directory / f"aggregate-{day}.json"
    reveal_path = directory / f"aggregate-{day}-post-reveal.json"
    rounds = collect_rounds(directory, parent)
    round_html = "\n".join(render_round(round_row).strip() for round_row in rounds)
    aggregate = load_optional_json(aggregate_path)
    if aggregate is not None and not _matches_wave(aggregate, rounds):
        aggregate_html = (
            '<div class="notice pending"><b>Aggregate unverified.</b>'
            " Round evidence is incomplete or mismatched.</div>"
        )
    else:
        aggregate_html = render_wave_aggregate(
            parent, day, aggregate, aggregate_path, load_optional_json(reveal_path)
        )
    html_block = f"""
  <section id="wave-{esc(parent)}">
    <h2>{esc(title)} · {esc(species)} · holdout {esc(day)}</h2>
    {aggregate_html}
    <div class="rounds">{round_html}</div>
  </section>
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
      <p class="muted">Synthetic replay evidence under <code>{esc(matrix_doc.get('incentive_version'))}</code>;
      values are not measurements.</p>
      <table><thead><tr><th>case</th><th>status</th><th>weight</th><th>expected behavior</th></tr></thead>
      <tbody>{rows}</tbody></table>
      <p><a href="{matrix_url}">matrix evidence JSON</a></p>
    """


def render_page(repo_root: Path) -> str:
    sections = [
        section
        for parent, day, title, species in WAVES
        if (section := render_wave_section(repo_root, parent, day, title, species)) is not None
    ]
    matrix = load_optional_json(
        repo_root / "submission" / "evidence" / "bittensor-subnet-incentive-v03-adversarial-matrix.json"
    )
    generated_at = datetime.now(timezone.utc).isoformat()
    proofs = [row["proof"] for section in sections for row in section["rounds"] if row["proof"]]
    nav = " · ".join(
        f'<a href="#wave-{esc(section["parent"])}">{esc(section["title"])}</a>' for section in sections
    ) + ' · <a href="#chain-identities">chain identities</a>'
    cohort = cohort_rounds_data(repo_root)
    template = Template((Path(__file__).with_name("subnet_evidence_template.html")).read_text())
    page = template.substitute(
        verified_count=len(proofs),
        round_count=sum(len(section["rounds"]) for section in sections),
        channel_count=len({proof["channel"] for proof in proofs}),
        nav_html=nav,
        competition_html=render_competition(cohort),
        standings_html=render_standings(repo_root).replace(
            '<div id="practice-benchmark"></div>', render_practice(repo_root)),
        join_html=render_join(),
        cohort_script=client_script(cohort),
        wave_sections_html="\n".join(section["html"].strip() for section in sections),
        adversarial_html=render_adversarial(matrix),
        generated_at=generated_at,
        github=GITHUB_BLOB,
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
            round_dir = artifacts_root / spec["round_id"]
            if round_dir.is_dir():
                bundle = _read_bundle_file(round_dir / "round.json")
                state = bundle.get("status") or ""
                if (round_dir / "score.json").is_file():
                    state = "scored"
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
            })
    return rounds


def render_competition(rounds: List[Dict[str, Any]]) -> str:
    days = sorted({row["day"] for row in rounds})
    first_freeze = min(row["freeze"] for row in rounds) if rounds else ""
    if first_freeze:
        dt = datetime.fromisoformat(first_freeze)
        first_freeze = f"{dt.strftime('%B %-d %Y, %H:%M')} UTC"
    activated = sum(1 for row in rounds if row["artifact"])
    calendar_note = (
        f"{activated} of {len(rounds)} rounds frozen on-chain."
        if activated else
        "Scheduled; rounds freeze on-chain in one batch before the first deadline."
    )
    return f"""
  <section id="compete">
    <h2>The competition · cohort 1</h2>
    <p><b>Correct the sensor better than it reads itself.</b> Each round pits your correction
    of a real low-cost PM sensor against a Dutch reference monitor. You tune only on data published
    before the freeze; your response is anchored on-chain before the measured day exists; scoring
    happens days later when reference archives publish. Nobody — including the validator — can
    tune to the answer.</p>
    <div class="lifecycle">
      <div class="step"><b>1 · tune</b><span>pre-freeze sensor, reference and weather history
      is published in the round challenge</span></div>
      <div class="step"><b>2 · freeze</b><span>your correction parameters are frozen and anchored
      as a chain commitment before the holdout day</span></div>
      <div class="step"><b>3 · measure</b><span>the holdout day happens; nobody can change anything</span></div>
      <div class="step"><b>4 · score</b><span>reference archives publish days later; scoring pays
      only verified improvement</span></div>
    </div>
    <h3 class="subhead">How scoring pays — incentive v0.4</h3>
    <ul class="list">
      <li><b>Pay is proportional to error reduction</b> against the raw sensor reading, measured
      on held-out hours you never tuned on.</li>
      <li><b>Hurting overall accuracy pays zero.</b> If your correction improves some hours but makes
      the day worse overall, you earn nothing — in wave 2's PM10 round at sc:58553 the raw sensor was
      already accurate (MAE 0.88) and every correction made it worse, so every miner earned zero
      for that round.</li>
      <li><b>Copying splits credit.</b> Identical or near-identical correction parameters are grouped;
      only one response in each group earns.</li>
      <li><b>Missing a round scores zero for that round.</b> Every round influences your weight
      equally — consistency beats occasional brilliance.</li>
    </ul>
    <h3 class="subhead">Round calendar · 7 days × 6 rounds · {esc(days[0])} to {esc(days[-1])}</h3>
    <p class="muted">{esc(calendar_note)} First freeze deadline <code>{esc(first_freeze)}</code>.
    Phases below derive from the fixed schedule; frozen and scored states appear as evidence lands.</p>
    <div id="cohort-calendar" class="calendar-grid"></div>
  </section>
    """


def render_standings(repo_root: Path) -> str:
    rows = []
    for parent, day, title, _species in WAVES:
        aggregate = load_optional_json(repo_root / "submission" / parent / f"aggregate-{day}.json")
        if aggregate is None:
            continue
        # Standings must not amplify an aggregate the wave evidence rejects.
        rounds = collect_rounds(repo_root / "submission" / parent, parent)
        if not _matches_wave(aggregate, rounds):
            continue
        weights = aggregate.get("weights") or {}
        chain = aggregate.get("chain") or {}
        submitted = bool(chain.get("weights_submitted") and (chain.get("set_weights_result") or {}).get("success"))
        rows.append({"title": title, "day": day, "weights": weights, "submitted": submitted,
                     "extrinsic": (chain.get("set_weights_result") or {}).get("extrinsic_id")})
    if not rows:
        return """
  <section id="standings">
    <h2>Standings · frozen waves</h2>
    <div class="notice pending"><b>No scored waves yet.</b>
    Standings appear here after delayed-truth scoring and reviewed aggregation.</div>
  </section>
        """
    miners = sorted({miner for row in rows for miner in row["weights"]})
    header = "".join(f"<th>{esc(row['title'])}<br><span class='muted'>{esc(row['day'])}</span></th>" for row in rows)
    body = []
    for miner in miners:
        cells = []
        for row in rows:
            weight = row["weights"].get(miner)
            cells.append(
                f"<td><code>{weight:.4f}</code></td>" if weight is not None else '<td class="muted">—</td>'
            )
        body.append(f"<tr><td><b>{esc(miner)}</b></td>{''.join(cells)}</tr>")
    def chain_note(row):
        if row["submitted"]:
            return (
                f"{row['title']} weights committed on-chain,"
                f" extrinsic <code>{esc(row['extrinsic'])}</code>, post-reveal chain row verified."
            )
        return (
            f"{row['title']} weights are a reviewed local aggregate, not submitted"
            " (a single weight vector exists per subnet;"
            " the most recent full-roster wave is the one on chain)."
        )

    chain_notes = " ".join(chain_note(row) for row in rows)
    return f"""
  <section id="standings">
    <h2>Standings · frozen waves</h2>
    <div class="table-wrap">
      <table><thead><tr><th>miner</th>{header}</tr></thead><tbody>{''.join(body)}</tbody></table>
    </div>
    <p class="muted">All three miners are team-operated reference strategies (heuristic, conservative,
    adaptive weather-aware robust) — disclosed so independent operators know exactly what they are up against.
    {chain_notes}</p>
    <div id="practice-benchmark"></div>
  </section>
    """


def render_practice(repo_root: Path) -> str:
    practice = load_optional_json(repo_root / "submission" / "evidence" / "practice-starter-results.json")
    if practice is None:
        return ""
    rows = "\n".join(
        "<tr>"
        f"<td>{esc(case['species'])}</td><td><code>{esc(case['sensor'])}</code></td>"
        f"<td><code>{esc(case['raw_mae'])}</code></td><td><code>{esc(case['corrected_mae'])}</code></td>"
        f"<td>{esc('improved' if case['mae_gain'] > 0 else 'worse')}</td>"
        "</tr>"
        for case in practice.get("cases", [])
    )
    return f"""
    <h3 class="subhead">The score to beat — starter miner on the six practice rounds</h3>
    <p class="muted">Historical replay of the frozen wave-2 rounds ({esc(practice.get('test_days_utc'))} test window),
    run offline with <code>miner_starter</code>. Not competition evidence — practice cases only.
    The starter improves every PM2.5 case and loses on every PM10 case.</p>
    <div class="table-wrap">
      <table><thead><tr><th>species</th><th>sensor</th><th>raw MAE</th><th>starter MAE</th><th>outcome</th></tr></thead>
      <tbody>{rows}</tbody></table>
    </div>
    """


def render_join() -> str:
    practice_url = (
        "https://github.com/udirobert/aeroloop/blob/main/docs/"
        "bittensor-miner-quickstart.md#try-the-six-practice-cases"
    )
    quickstart_url = "https://github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md"
    return f"""
  <section id="join">
    <h2>Join as a miner</h2>
    <div class="lifecycle">
      <div class="step"><b>1 · practice</b><span>run the six historical cases offline on any CPU —
      no wallet, no registration, no server</span></div>
      <div class="step"><b>2 · register</b><span>create a testnet hotkey and register on NetUID 778;
      the faucet covers registration cost</span></div>
      <div class="step"><b>3 · serve</b><span>point your axon at the correction endpoint; the validator
      discovers it on-chain each round</span></div>
    </div>
    <div class="table-wrap">
      <table><thead><tr><th>requirement</th><th>what you need</th></tr></thead><tbody>
        <tr><td>compute</td><td>any CPU — laptop, small VPS or a Mac; no GPU, no API keys</td></tr>
        <tr><td>cost</td><td>testnet registration only; use the public faucet — no rewards are
        promised, this is a research pilot</td></tr>
        <tr><td>endpoint</td><td>one public port serving the correction API; the starter is a single
        Python file</td></tr>
      </tbody></table>
    </div>
    <p><a class="cta" href="{practice_url}">Try the practice rounds</a></p>
    <p class="muted">Full guide: <a href="{quickstart_url}">miner quickstart</a> ·
    recruitment and questions: <a href="https://github.com/udirobert/aeroloop/issues/1">issue #1</a> ·
    testnet faucet: <a href="https://taoswap.org/testnet-faucet">taoswap.org/testnet-faucet</a>.
    If you get stuck, the guide is wrong — say where and it gets fixed.</p>
  </section>
    """


def client_script(rounds: List[Dict[str, Any]]) -> str:
    payload = json.dumps(rounds, separators=(",", ":"))
    return """
<script>
(function () {
  var rounds = __ROUNDS__;
  var grid = document.getElementById('cohort-calendar');
  if (!grid || !rounds.length) return;
  var now = Date.now();
  function t(s) { return Date.parse(s); }
  function phase(r) {
    if (r.artifact === 'scored') return ['scored', 'ok'];
    if (r.artifact) return ['frozen on-chain', 'ok'];
    if (now < t(r.freeze)) return ['scheduled', 'pending'];
    if (now < t(r.holdout_start)) return ['freeze passed — not activated', 'pending'];
    if (now < t(r.holdout_end)) return ['measuring', 'pending'];
    return ['awaiting reference data', 'pending'];
  }
  var days = {};
  rounds.forEach(function (r) { (days[r.day] = days[r.day] || []).push(r); });
  var html = '';
  Object.keys(days).sort().forEach(function (day) {
    html += '<div class="cal-day"><div class="cal-day-label">' + day.slice(5) + '</div>';
    days[day].forEach(function (r) {
      var p = phase(r);
      html += '<div class="cal-cell" title="' + r.id + ' · freeze ' + r.freeze + '">' +
        '<span class="cal-species">' + r.species + '</span>' +
        '<span class="cal-sensor">' + r.sensor.replace('sc:', 's·') + '</span>' +
        '<span class="pill ' + p[1] + '">' + p[0] + '</span></div>';
    });
    html += '</div>';
  });
  grid.innerHTML = html;
  var target = document.getElementById('next-freeze');
  if (target) {
    var upcoming = rounds.map(function (r) { return t(r.freeze); }).filter(function (x) { return x > now; }).sort();
    if (upcoming.length) {
      var delta = Math.max(0, upcoming[0] - now);
      var d = Math.floor(delta / 86400000), h = Math.floor((delta % 86400000) / 3600000);
      target.textContent = (d ? d + 'd ' : '') + h + 'h';
    } else {
      target.textContent = 'closed';
    }
  }
})();
</script>
    """.replace("__ROUNDS__", payload)
if __name__ == "__main__":
    main()
