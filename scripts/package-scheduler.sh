#!/usr/bin/env bash
# Package the wallet-free frozen-wave scheduler for a dedicated Linux worker.
# Source-only: checked-out tree including uncommitted units; no symlinks, no
# recursion, never overwrites an existing archive.
set -euo pipefail
[[ $# == 1 ]] || { echo 'Usage: bash scripts/package-scheduler.sh OUT.tar.gz' >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
python3 - "$root" "$1" <<'PY'
import hashlib
import json
import sys
import tarfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
out = sys.argv[2]


def checked(name):
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f'refusing missing, symlinked or non-regular input: {name}')
    return path


files = [
    'ops/aeroloop-scheduler.service',
    'ops/aeroloop-scheduler.timer',
    'backend/requirements-scheduler.txt',
    'backend/aeroloop_subnet/pilot-waves.json',
]
files += [f'backend/{name}.py' for name in (
    'agent', 'prediction', 'db', 'evaluation', 'reppo',
    'sensors/__init__', 'sensors/sensor_community', 'sensors/luchtmeetnet',
)]
files += [f'backend/aeroloop_subnet/{name}.py' for name in (
    '__init__', 'chain', 'chain_round', 'client', 'fixtures', 'forward_aggregate',
    'forward_proof', 'forward_round', 'forward_wave', 'miner', 'protocol',
    'real_fixture', 'scheduled_wave', 'validator', 'validator_runner',
    'validator_scheduler',
)]

ALLOWED_SOURCES = {
    '../../submission/forward-rounds': 'miners-wave1.json',
    '../../submission/forward-rounds-wave2': 'miners-wave2.json',
}

plan = json.loads(checked('backend/aeroloop_subnet/pilot-waves.json').read_text())
for wave in plan:
    source_rel = wave['source']
    miners = wave['miners']
    if source_rel not in ALLOWED_SOURCES or miners != ALLOWED_SOURCES[source_rel]:
        raise ValueError(f"{wave['id']}: unexpected source or roster in plan")
    if Path(miners).name != miners:
        raise ValueError(f"{wave['id']}: roster must be a single-segment name")
    # wave sources resolve relative to backend/aeroloop_subnet/, so
    # '../../submission/<dir>' is the repository's own submission/<dir>
    source = 'submission/' + Path(source_rel).name
    files.append(f'{source}/{miners}')
    for name, pin in wave['rounds'].items():
        if not name or name in ('.', '..') or Path(name).name != name:
            raise ValueError(f"{wave['id']}: unsafe round directory name {name!r}")
        prefix = f'{source}/{name}'
        pretruth = checked(f'{prefix}/pretruth.json').read_bytes()
        if hashlib.sha256(pretruth).hexdigest() != pin:
            raise ValueError(f"{wave['id']}: pretruth digest mismatch for {name}")
        for filename in ('round.json', 'pretruth.json', 'chain-anchor.json'):
            files.append(f'{prefix}/{filename}')
        # recovery receipts exist only where the original extrinsic was lost
        receipt = f'{prefix}/chain-recovery.json'
        anchor = json.loads(checked(f'{prefix}/chain-anchor.json').read_bytes())
        if anchor.get('submit_result') is None or (root / receipt).exists():
            files.append(receipt)

# validate every input before creating any output
inputs = [(checked(name), name) for name in files]
with tarfile.open(out, 'x:gz') as archive:
    for path, name in inputs:
        archive.add(path, arcname=name, recursive=False)

data = Path(out).read_bytes()
print(f'{out}: {len(data)} bytes sha256={hashlib.sha256(data).hexdigest()}')
PY
