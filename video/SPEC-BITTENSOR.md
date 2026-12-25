# SPEC — "65 hours held back" (AeroLoop Bittensor final demo)

GOAL:   a Bittensor hackathon judge understands the subnet commodity, sees the
        live testnet loop, and remembers why the incentive design is hard to game.
OUTPUT: HyperFrames, 1920×1080, 30fps → final hackathon demo MP4 (not committed).
TIME:   122 s × 30 = 3660 frames. Scene-local voice files drive the cuts.

LOOK:   the medium is an evidence-room ledger.
        ground   #0e1216 deep ink, faint horizontal ledger rules, 4% grain
        ink      #e6ede8
        accent   #57e6c9 phosphor cyan — accepted evidence, reference series,
                 weights, endmark
        fail     #ff5b4d — hidden holdout boundary and rejected behavior only
        dim      #7d8f8a labels/hairlines
        display  Inter 850/900, tabular numbers for metrics and weights
        mono     JetBrains Mono 400/700 for evidence, endpoints, hashes, labels
        no purple-blue gradients, glow, glassmorphism, particles, floating logos

OBJECTS: real measurement chart (`assets/real-pair-chart.svg`, generated from
         the committed fixture); black validator holdout blind; challenge card;
         two miner cards; signed-request seam; metric readouts; incentive rule
         stamps; weight matrix rows; verification appendix card; AeroLoop endmark.

MOTION: enters power3.out 0.28–0.42s from y+18 or x±24; evidence lines print in
        order; the holdout blind slides rather than fades; numbers settle once
        and do not breathe; no camera drift; cuts land on narration scene starts.

AUDIO:  assets/voice108/v01…v08.wav — Kokoro `bm_george`, generated free on the
        Daytona sandbox because HeyGen voice would cost credits. Music bed: the
        existing assets/music.wav extended offline/remote only as needed; keep it
        well under voice. Captions are short scene-level lines, not word-by-word
        repetitions of every sentence.

SHOTS (host data-start → duration, scene id, voice start):
  0.0   b01-hidden     11.0s  v01 at 0.45s. Real chart; the post-cutoff region is
                            covered by a black validator blind stamped "65 HOURS
                            HELD BACK". Line: miners never see the answer.
 11.0   b02-data       17.0s  v02 at 11.45s. Chart remains but the blind splits
                            into tune/holdout evidence cards: 128 tune rows,
                            65 hidden rows, sensor.community sc:89661, RIVM
                            NL49680, real measurements / no synthetic labels.
 28.0   b03-live       17.0s  v03 at 28.45s. Live subnet diagram: validator UID0,
                            miner-a UID1, miner-b UID2, stable Fly.io IP ports,
                            btauth/1 signed request/response commitments.
 45.0   b04-score      18.0s  v04 at 45.45s. Scoring table with incumbent MAE
                            8.964 falling to heuristic 3.366 and conservative
                            5.807; per-window improvements appear beneath.
 63.0   b05-incentive  16.0s  v05 at 63.45s. Rule wall built one at a time:
                            zero improvement = zero; exact/near duplicates grouped;
                            median window credit; latency only a weak cost proxy.
 79.0   b06-chain      16.0s  v06 at 79.45s. UID mapping, exact evidence weights
                            0.63846733/0.36153267, commit extrinsic 8739043-0007,
                            timelock → public weight row. If post-reveal capture
                            is available before render, show its exact chain row;
                            otherwise label the commit as timelocked.
 95.0   b07-market     18.0s  v07 at 95.45s. Buyer artifact: verification appendix
                            for a sensor/site/month; first UK construction/dust
                            operators defending PM10 data, then EU sensor networks
                            under tighter compliance. No certification claims.
113.0   b08-endcard     9.0s  v08 at 113.45s. Wisp/ledger line draws → AeroLoop →
                            github.com/udirobert/aeroloop → "Bittensor testnet
                            NetUID 778".

FACTS THAT MUST STAY EXACT:
  fixture  nl-sc89661-nl49680-pm25-2026-10-31_2026-11-08
  split    128 tune rows / 65 holdout rows, 193 contiguous hourly rows
  incumbent MAE 8.964; miner MAEs 3.366 and 5.807
  windows  heuristic 3.917/6.868/5.932; conservative 2.259/3.811/3.359
  weights  UID1 0.63846733; UID2 0.36153267
  commit   8739043-0007; NetUID 778; UIDs validator 0, miners 1/2
  endpoints 137.66.7.96:8918 and 137.66.7.96:8919

BANNED: fake explorer UI, invented dashboard screens, synthetic data presented
        as measurement, certification language, unsupported market sizing,
        bullet-only slides, three-card feature rows, "Introducing", unlock /
        seamless / revolutionary language, logo docked in every scene.

QA:     frame 0 has chart + holdout blind; f~330 tune/holdout split readable;
        f~900 live UIDs/endpoints readable; f~1500 all three MAEs visible;
        f~2100 all four incentive rules visible; f~2550 exact weights + commit
        visible; f~3300 buyer artifact readable; final URL and NetUID hold 2s.
