"""Render the static PM10 report and standings from offline pilot evidence."""

from __future__ import annotations

import html
import urllib.parse
from pathlib import Path
from string import Template

from .pilot_results import report_data

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = (Path(__file__).resolve().parent / 'pilot_template.html').read_text()
GITHUB_BASE = 'https://github.com/udirobert/aeroloop/blob/main/submission/forward-rounds-wave2'


def _esc(value) -> str:
    return html.escape(str(value), quote=True)


def _fmt2(value) -> str:
    return f'{float(value):.2f}'


def _csv_link(site: dict) -> str:
    rows = ['UTC,raw_pm10,corrected_pm10,reference_pm10']
    for ts, raw, corrected, reference in site['hours']:
        rows.append(f'{ts},{raw},{corrected},{reference}')
    payload = urllib.parse.quote('\n'.join(rows) + '\n', safe='')
    return f'data:text/csv;charset=utf-8,{payload}'


def _decision_html(data: dict) -> str:
    sites = data['sites']
    bits = []
    all_worse = all(s['corrected']['mae'] > s['raw']['mae'] for s in sites)
    if all_worse:
        bits.append(
            '<section class="panel decision"><b>Buyer decision:</b> '
            'keep the raw readings for this comparison — the corrected '
            'series had higher error at every site.</section>')
    total_events = sum(int(s['events']) for s in sites)
    if total_events == 0:
        bits.append(
            '<div class="notice key"><b>No reference events at or above '
            '190 µg/m³.</b> The highest hourly reference reading was '
            f"{max(s['peak'] for s in sites):.2f} µg/m³. These readings "
            'cannot show whether an alarm would catch a dust event at '
            'the UK action level.</div>')
    return ''.join(bits)


def _bars_html(data: dict) -> str:
    sites = data['sites']
    scale = max(max(s['raw']['mae'], s['corrected']['mae']) for s in sites) or 1
    out = []
    for s in sites:
        label = _esc(f"{s['sensor']} → {s['station']}")
        rows = []
        for kind in ('raw', 'corrected'):
            mae = s[kind]['mae']
            rows.append(
                f'<div class="bar-row"><span>{kind.title()}</span>'
                f'<div class="bar-track"><div class="bar-fill {kind}" '
                f'style="width:{100 * mae / scale:.2f}%"></div></div>'
                f'<span class="bar-num">{_fmt2(mae)} µg/m³</span></div>')
        out.append(
            f'<div class="bar-site"><div class="label">{label} '
            f'<span class="note">({len(s["hours"])} test hours)</span></div>'
            + ''.join(rows) + '</div>')
    return ''.join(out)


def _site_section(site: dict) -> str:
    sensor = _esc(site['sensor'])
    station = _esc(site['station'])
    directory = urllib.parse.quote(str(site['directory']), safe='')
    rows = ''.join(
        f'<tr><td>{_esc(ts)}</td><td>{_fmt2(raw)}</td>'
        f'<td>{_fmt2(corrected)}</td><td>{_fmt2(reference)}</td></tr>'
        for ts, raw, corrected, reference in site['hours'])
    missed = ('Not tested' if int(site['events']) == 0 else
              f"{int(site['raw']['missed'])} raw · "
              f"{int(site['corrected']['missed'])} corrected")
    false_alarms = (f"{int(site['raw']['false_alarms'])} raw · "
                    f"{int(site['corrected']['false_alarms'])} corrected")
    base = f'{GITHUB_BASE}/{directory}'
    return f'''
<section class="panel" id="site-{_esc(directory)}">
  <h3>{sensor} vs RIVM {station}</h3>
  <dl class="site-meta">
    <div><dt>Test hours</dt><dd>{len(site['hours'])}</dd></div>
    <div><dt>Training hours</dt><dd>{int(site['training_hours'])}</dd></div>
    <div><dt>Fitted offset</dt><dd>{_fmt2(site['bias'])} µg/m³</dd></div>
    <div><dt>Peak reference</dt><dd>{_fmt2(site['peak'])} µg/m³</dd></div>
    <div><dt>Raw MAE</dt><dd>{_fmt2(site['raw']['mae'])} µg/m³</dd></div>
    <div><dt>Corrected MAE</dt><dd>{_fmt2(site['corrected']['mae'])} µg/m³</dd></div>
    <div><dt>Missed alarms</dt><dd>{missed}</dd></div>
    <div><dt>False alarms</dt><dd>{false_alarms}</dd></div>
  </dl>
  <p class="note digest">pretruth SHA-256 {_esc(site['digest'])}</p>
  <p class="note">
    <a href="{base}/pretruth.json">pretruth.json</a> ·
    <a href="{base}/chain-anchor.json">chain-anchor.json</a> —
    committed at {_esc(site['anchor'])}: a future competition commitment,
    not proof of a historical forecast.</p>
  <p><a download="{_esc(directory)}.csv" href="{_csv_link(site)}">Download hourly CSV</a></p>
  <details>
    <summary>Hourly records — {len(site['hours'])} hours, 23–24 December UTC</summary>
    <div class="table-wrap" role="region" aria-label="hourly {sensor} records">
      <table>
        <thead><tr><th>UTC</th><th>Raw (µg/m³)</th><th>Corrected (µg/m³)</th><th>Reference (µg/m³)</th></tr></thead>
        <tbody>{rows}</tbody>
      </table>
    </div>
  </details>
</section>'''


def _forward_html(data: dict) -> str:
    if not data.get('forward'):
        return ('<p class="notice">No reviewed scores yet for the '
                '27 December PM10 holdout.</p>')
    parts = []
    for item in data['forward']:
        rows = [(
            'raw sensor', item['raw']['mae'], item['raw']['missed'],
            item['raw']['false_alarms'])]
        rows += [
            (miner_id, m['mae'], m['missed'], m['false_alarms'])
            for miner_id, m in item['miners'].items()]
        body = ''.join(
            f'<tr><td>{_esc(name)}</td><td>{_fmt2(mae)}</td>'
            f'<td>{"Not tested" if int(item["events"]) == 0 else int(missed)}</td>'
            f'<td>{int(fa)}</td></tr>'
            for name, mae, missed, fa in rows)
        parts.append(f'''
  <h3>{_esc(item['sensor'])}</h3>
  <p class="note">{int(item['hours'])} test hours ·
    {int(item['events'])} reference events at or above the 190 µg/m³ level</p>
  <div class="table-wrap"><table>
    <thead><tr><th>Series</th><th>MAE µg/m³</th><th>Missed alarms</th><th>False alarms</th></tr></thead>
    <tbody>{body}</tbody></table></div>''')
    return ''.join(parts)


WAVE_LABELS = {
    'wave-1': ('Wave 1 · PM2.5', 'wave-forward-rounds'),
    'wave-2': ('Wave 2 · PM2.5 + PM10', 'wave-forward-rounds-wave2'),
}


def _board_html(wave: dict) -> str:
    status = wave['status']
    label, anchor = WAVE_LABELS[wave['id']]
    cells = []
    for row in wave['rows']:
        if status == 'pending':
            weight = positive = '<span class="dash">—</span>'
        else:
            weight = '<span class="dash">—</span>'
            if row['weight'] is not None:
                weight = (f"{row['weight']:.8f}".rstrip('0').rstrip('.') or '0')
            positive = '<span class="dash">—</span>'
            if row['positive'] is not None:
                positive = str(int(row['positive']))
        cells.append(
            f'<tr><td>{_esc(row["miner"])}</td><td>{int(row["responses"])}</td>'
            f'<td>{positive}</td><td>{weight}</td></tr>')
    headings = {
        'pending': 'Pending — no ranks yet',
        'ranked': 'Ranked by proposed share',
        'no_credit': 'No positive credit — no winner',
    }
    note = headings.get(status, _esc(status))
    return f'''
<div class="board">
  <h3>{label}</h3>
  <p class="note">{_esc(wave['day'])} · {int(wave['rounds'])} rounds · {note} ·
    <a href="subnet-evidence.html#{anchor}">round evidence</a></p>
  <div class="table-wrap"><table>
    <thead><tr><th>Miner</th><th>Replies</th><th>Credited</th><th>Proposed share</th></tr></thead>
    <tbody>{''.join(cells)}</tbody></table></div>
</div>'''


def render(data: dict) -> str:
    sites = data['sites']
    return Template(TEMPLATE).substitute(
        decision_html=_decision_html(data),
        bars_html=_bars_html(data),
        test_hours=max(len(s['hours']) for s in sites) if sites else 0,
        training_hours=sites[0]['training_hours'] if sites else 0,
        site_sections_html=''.join(_site_section(s) for s in sites),
        forward_html=_forward_html(data),
        boards_html=''.join(_board_html(w) for w in data.get('waves', [])),
    )


if __name__ == '__main__':
    (ROOT / 'frontend/pm10-report.html').write_text(render(report_data(ROOT)))
