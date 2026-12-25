import json
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

root = Path('/work/aeroloop-video')
out = root / 'voice108'
out.mkdir(parents=True, exist_ok=True)
lines = {
    'v01-hidden': (
        'A low-cost air quality sensor can drift for months before anyone trusts it less. '
        'AeroLoop turns correction into a subnet commodity.'
    ),
    'v02-data': (
        'This round uses a real sensor dot community sensor in the Netherlands and a Dutch '
        'national reference monitor. Miners receive one hundred twenty-eight hourly rows. The '
        'final sixty-five hours stay with the validator. They never see the answer.'
    ),
    'v03-live': (
        'On Bittensor testnet subnet seven seven eight, two authenticated miners run on stable '
        'fly dot io endpoints. The validator signs each challenge request. Each miner signs back '
        'correction parameters and a commitment hash.'
    ),
    'v04-score': (
        'Then the hidden window is revealed only inside scoring. The raw sensor error is eight '
        'point nine six four micrograms per cubic metre. The heuristic miner reaches three point '
        'three six six. The conservative miner reaches five point eight zero seven.'
    ),
    'v05-incentive': (
        'But improvement is not enough. Exact and near duplicates are grouped. Zero improvement '
        'earns zero. Median window credit stops one lucky period from dominating, and latency is '
        'only a small cost signal.'
    ),
    'v06-chain': (
        'The validator maps evidence to miner IDs and commits weights on chain: sixty-three point '
        'eight percent and thirty-six point two percent. Commit reveal makes the result publicly '
        'verifiable after the timelock.'
    ),
    'v07-market': (
        'For construction dust monitoring, this means an independent appendix that shows whether '
        'sensor corrections actually worked. First buyers are operators who must defend PM ten '
        'data; next are European sensor networks facing tighter compliance.'
    ),
    'v08-end': 'AeroLoop: verified sensor correction, produced by miners, scored against truth.'
}
kokoro = Kokoro(str(root / 'kokoro-v1.0.int8.onnx'), str(root / 'voices-v1.0.bin'))
meta = {}
for key, text in lines.items():
    samples, rate = kokoro.create(text, voice='bm_george', speed=1.08, lang='en-gb')
    path = out / f'{key}.wav'
    sf.write(path, samples, rate)
    meta[key] = {
        'path': str(path),
        'text': text,
        'duration_s': round(len(samples) / rate, 3),
        'sample_rate': rate,
    }
(root / 'voice108-meta.json').write_text(json.dumps(meta, indent=2) + '\n')
print(json.dumps(meta, indent=2))
