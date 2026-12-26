"""Display-layer tests for the static pilot report (synthetic inputs only)."""

import urllib.parse

from aeroloop_subnet.pilot_page import render


def site(**overrides):
    base = {
        'sensor': 'sc:1<img>', 'station': 'NL1',
        'training_hours': 96, 'bias': 1.5,
        'raw': {'mae': 3.0, 'missed': 0, 'false_alarms': 0},
        'corrected': {'mae': 4.0, 'missed': 0, 'false_alarms': 0},
        'events': 0, 'peak': 20.0,
        'anchor': '2026-12-26T01:00:00+00:00',
        'directory': 'pm10-sc1',
        'digest': 'ab' * 32,
        'hours': [['2026-12-23T00:00:00+00:00', 10.123456, 11.623456, 9.5]],
    }
    base.update(overrides)
    return base


def wave(status='pending', rows=None, wave_id='wave-1'):
    if rows is None:
        rows = [{'miner': 'miner-a', 'responses': 4,
                 'weight': None, 'positive': None}]
    return {'id': wave_id, 'day': '2026-12-26', 'rounds': 4,
            'status': status, 'rows': rows}


def test_pending_dashes():
    page = render({'sites': [site()], 'waves': [wave()], 'forward': []})
    assert page.count('<span class="dash">—</span>') == 2
    assert 'Pending — no ranks yet' in page


def test_no_credit_zero_weight():
    page = render({'sites': [site()], 'waves': [wave(
        status='no_credit',
        rows=[{'miner': 'miner-a', 'responses': 4,
               'weight': 0.0, 'positive': 0}])], 'forward': []})
    assert 'no winner' in page
    assert '<td>0</td>' in page


def test_ranked_cells():
    page = render({'sites': [site()], 'waves': [wave(
        status='ranked',
        rows=[{'miner': 'miner-a', 'responses': 4, 'weight': 0.7, 'positive': 3},
              {'miner': 'miner-b', 'responses': 4, 'weight': 0.3, 'positive': 1}])],
        'forward': []})
    assert '<td>0.7</td>' in page and '<td>0.3</td>' in page
    assert '<td>3</td>' in page and '<td>1</td>' in page


def test_escaping_and_links():
    page = render({'sites': [site()], 'waves': [], 'forward': []})
    assert '<img>' not in page
    assert 'sc:1&lt;img&gt;' in page
    assert 'submission/forward-rounds-wave2/pm10-sc1/pretruth.json' in page
    assert 'submission/forward-rounds-wave2/pm10-sc1/chain-anchor.json' in page


def test_forward_branch_and_pending_notice():
    forward = [{
        'sensor': 'sc:1', 'hours': 20, 'events': 0,
        'raw': {'mae': 3.0, 'missed': 0, 'false_alarms': 0},
        'miners': {
            'miner-a': {'mae': 2.5, 'missed': 0, 'false_alarms': 0},
            'miner-b': {'mae': 3.5, 'missed': 0, 'false_alarms': 1},
        },
    }]
    page = render({'sites': [site()], 'waves': [wave(
        status='ranked',
        rows=[{'miner': 'miner-a', 'responses': 4, 'weight': 0.7, 'positive': 3},
              {'miner': 'miner-b', 'responses': 4, 'weight': 0.3, 'positive': 1}])],
        'forward': forward})
    assert '2.50' in page and '3.50' in page
    assert '20 test hours' in page
    assert 'Proposed share' in page
    assert 'not submitted chain weights' in page

    empty = render({'sites': [site()], 'waves': [], 'forward': []})
    assert 'No reviewed scores yet for the 27 December PM10 holdout' in empty


def test_csv_download_full_precision():
    page = render({'sites': [site()], 'waves': [], 'forward': []})
    assert 'download="pm10-sc1.csv"' in page
    start = page.index('data:text/csv;charset=utf-8,')
    href = page[start:page.index('"', start)]
    csv = urllib.parse.unquote(href.split(',', 1)[1])
    assert csv.startswith('UTC,raw_pm10,corrected_pm10,reference_pm10\n')
    assert '10.123456' in csv


def test_not_tested_when_no_events():
    page = render({'sites': [site()], 'waves': [], 'forward': []})
    assert 'Not tested' in page
    with_events = render({
        'sites': [site(events=2, raw={'mae': 3.0, 'missed': 1, 'false_alarms': 0})],
        'waves': [], 'forward': []})
    assert '<dd>1 raw ·' in with_events


def test_buyer_decision_only_when_all_worse():
    all_worse = render({'sites': [site()], 'waves': [], 'forward': []})
    assert 'keep the raw readings' in all_worse
    better = render({'sites': [site(raw={'mae': 5.0, 'missed': 0, 'false_alarms': 0})],
                     'waves': [], 'forward': []})
    assert 'Buyer decision' not in better
