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
    template = Template((Path(__file__).with_name("subnet_evidence_template.html")).read_text())
    page = template.substitute(
        verified_count=len(proofs),
        round_count=sum(len(section["rounds"]) for section in sections),
        channel_count=len({proof["channel"] for proof in proofs}),
        nav_html=nav,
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


if __name__ == "__main__":
    main()
