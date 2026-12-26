"""Build the static judge-facing Bittensor subnet evidence page."""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from string import Template
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]
GITHUB_BLOB = "https://github.com/udirobert/aeroloop/blob/main"


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def read_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text())


def collect_rounds(repo_root: Path) -> List[Dict[str, Any]]:
    waves = [
        ("forward-rounds", "wave 1 · PM2.5 · holdout 2026-12-26"),
        ("forward-rounds-wave2", "wave 2 · PM2.5+PM10 · holdout 2026-12-27"),
    ]
    rounds: List[Dict[str, Any]] = []
    for parent_name, wave_label in waves:
        rounds_dir = repo_root / "submission" / parent_name
        if not rounds_dir.exists():
            continue
        for round_dir in sorted(path for path in rounds_dir.iterdir() if path.is_dir()):
            if not (round_dir / "chain-anchor.json").exists():
                continue
            state = read_json(round_dir / "round.json")
            pretruth = read_json(round_dir / "pretruth.json")
            anchor = read_json(round_dir / "chain-anchor.json")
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
            timing = anchor.get("timing_proof") or {}
            rounds.append({
                "directory": round_dir.name,
                "artifact_parent": parent_name,
                "wave_label": wave_label,
                "round_id": state["round_id"],
                "subject": state["subject"]["uid"],
                "reference": state["reference"]["station"],
                "species": state["species"],
                "frozen_at": pretruth["collection_completed_at"],
                "sha256": anchor["pretruth_sha256"],
                "channel": anchor["channel"],
                "extrinsic": (anchor.get("submit_result") or {}).get("extrinsic_id") or "not recorded",
                "chain_timestamp": timing.get("chain_timestamp", "timestamp unavailable"),
                "before_deadline": timing.get("before_response_deadline"),
                "before_holdout": timing.get("before_holdout_start"),
                "responses": responses,
            })
    return rounds


def load_optional_json(path: Path) -> Dict[str, Any] | None:
    if not path.exists():
        return None
    return read_json(path)


def render_round(round_row: Dict[str, Any]) -> str:
    artifact_base = (
        f"{GITHUB_BLOB}/submission/{round_row['artifact_parent']}/{round_row['directory']}"
    )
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
    return f"""
      <article class="round-card">
        <div class="round-head">
          <div>
            <h3>{esc(round_row['species'])} · {esc(round_row['subject'])} vs {esc(round_row['reference'])}</h3>
            <div class="muted mono">{esc(round_row['round_id'])}</div>
            <div class="muted">{esc(round_row['wave_label'])}</div>
          </div>
          <span class="pill ok">before truth</span>
        </div>
        <dl class="facts">
          <div><dt>frozen</dt><dd>{esc(round_row['frozen_at'])}</dd></div>
          <div><dt>channel</dt><dd>{esc(round_row['channel'])}</dd></div>
          <div><dt>commitment</dt><dd><code>{esc(round_row['extrinsic'])}</code></dd></div>
          <div><dt>chain time</dt><dd>{esc(round_row['chain_timestamp'])}</dd></div>
        </dl>
        <div class="hash"><span>pretruth SHA-256</span><code>{esc(round_row['sha256'])}</code></div>
        <table>
          <thead><tr><th>miner</th><th>status</th><th>model</th><th>latency</th><th>scale</th><th>bias</th><th>humidity</th><th>wind</th><th>precip</th></tr></thead>
          <tbody>{response_rows}</tbody>
        </table>
        <a href="{artifact_base}/pretruth.json">pretruth.json</a>
        · <a href="{artifact_base}/chain-anchor.json">chain-anchor.json</a>
      </article>
    """


def render_aggregate(aggregate: Dict[str, Any] | None, post_reveal: Dict[str, Any] | None) -> str:
    if aggregate is None:
        return """
        <div class="notice pending"><b>Forward scoring is pending.</b>
        The validator is deliberately waiting for the 2026-12-26 sensor.community and RIVM archives.
        <code>aggregate-2026-12-26.json</code> will appear here after scoring, aggregation and weight submission.</div>
        """
    weights = "\n".join(
        f"<tr><td>{esc(miner)}</td><td><code>{esc(weight)}</code></td></tr>"
        for miner, weight in sorted((aggregate.get("weights") or {}).items())
    )
    chain = aggregate.get("chain") or {}
    result = chain.get("set_weights_result") or {}
    extrinsic = result.get("extrinsic_id") or "not recorded"
    reveal_html = ""
    post_reveal_url = f"{GITHUB_BLOB}/submission/forward-rounds/aggregate-2026-12-26-post-reveal.json"
    if post_reveal is not None:
        reveal_html = f"""
        <div class="notice {'ok' if post_reveal.get('matches_expected_within_0_005') else 'pending'}">
          <b>Post-reveal chain readback.</b>
          match: <code>{esc(post_reveal.get('matches_expected_within_0_005'))}</code>;
          row: <code>{esc(json.dumps(post_reveal.get('chain_weight_row'), sort_keys=True))}</code>
        </div>
        <p><a href="{post_reveal_url}">post-reveal evidence JSON</a></p>
        """
    return f"""
      <div class="notice ok"><b>Forward aggregate complete.</b>
      Commitment extrinsic: <code>{esc(extrinsic)}</code></div>
      <table><thead><tr><th>miner</th><th>aggregate weight</th></tr></thead><tbody>{weights}</tbody></table>
      <p><a href="{GITHUB_BLOB}/submission/forward-rounds/aggregate-2026-12-26.json">aggregate evidence JSON</a></p>
      {reveal_html}
    """


def render_adversarial(matrix_doc: Dict[str, Any] | None) -> str:
    if matrix_doc is None:
        return "<p class=\"muted\">Adversarial matrix artifact not found.</p>"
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
    rounds = collect_rounds(repo_root)
    aggregate = load_optional_json(repo_root / "submission" / "forward-rounds" / "aggregate-2026-12-26.json")
    post_reveal = load_optional_json(
        repo_root / "submission" / "forward-rounds" / "aggregate-2026-12-26-post-reveal.json"
    )
    matrix = load_optional_json(
        repo_root / "submission" / "evidence" / "bittensor-subnet-incentive-v03-adversarial-matrix.json"
    )
    generated_at = datetime.now(timezone.utc).isoformat()
    round_html = "\n".join(render_round(round_row).strip() for round_row in rounds)
    template = Template((Path(__file__).with_name("subnet_evidence_template.html")).read_text())
    return template.substitute(
        round_count=len(rounds),
        channel_count=len({round_row["channel"] for round_row in rounds}),
        round_html=round_html,
        aggregate_html=render_aggregate(aggregate, post_reveal),
        adversarial_html=render_adversarial(matrix),
        generated_at=generated_at,
        github=GITHUB_BLOB,
    )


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
