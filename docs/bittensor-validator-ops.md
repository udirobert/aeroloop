# Validator operations — scheduled frozen waves

How the operator moves an explicitly enrolled wave from `WAITING_FOR_TRUTH` to
a reviewed weight proposal. This first scheduler phase **only observes pinned,
frozen plans**: it never opens rounds, never collects responses, never signs
anything, and never touches the chain. Collection, signing and weight
submission stay separate, manual, operator-approved steps.

## GitHub Actions pilot (alternative to a Linux host)

Use exactly one scheduler. Do not install the systemd timer or cron as well.
The `Frozen wave review` workflow is for `udirobert/aeroloop` on `main` only.
It checks out `0f35437e014ee53260f10a0b0f0556da1d5f9ff3` so later work cannot
silently change the pilot inputs. Standard Linux runner, read-only Actions and
contents permissions, no wallet, SDK, repository writes, or deployment.
**The artifacts and logs are public**: scores, errors and unsigned proposals
are review material, not submitted weights. Artifacts expire after 30 days.
Only use this option if public staging is approved.

The one-time manual dispatch on 26 December 2026 UTC establishes a checkpoint
before any holdout closes. Scheduled attempts are at :17 past 00, 01, 02, 04,
07, 11, 16 and 21 UTC on 27–29 December. Actual start times depend on runner
availability; GitHub can delay or drop a trigger. No scoring outside
26–29 December 2026. The internal retry delay is a minimum, not a polling
interval. Each tick restores the most recent pilot artifact only after
checking workflow origin, branch and checksum. Missing checkpoints after
bootstrap require manual review. Inspect the latest successful upload even if
its job needs manual review. Disable the workflow once both waves are
terminal, and download the last artifact to a new private review folder before
expiry. A changed runner checkout path will require manual review because
source paths are pinned in database fingerprints.

Activation is a **separate approved push plus manual dispatch** — this document
only describes the option; nothing is live until the operator approves it.

### Operator inspection (GitHub Actions)

```bash
gh run list --workflow frozen-waves.yml --repo udirobert/aeroloop
gh run download "$RUN_ID" --repo udirobert/aeroloop --name pilot-778-dec-2026 --dir data/review/"$RUN_ID"
(cd data/review/"$RUN_ID" && shasum -a 256 -c waves.sha256)
```

Then read `status.json` (per-wave status, attempts, last error, next action)
and the `review/wave-*/` exports inside the downloaded directory.

## Report and leaderboard

From `backend/`, run the following offline in the subnet environment:

```bash
.venv-subnet/bin/python -m aeroloop_subnet.pilot_page
.venv-subnet/bin/python -m aeroloop_subnet.subnet_evidence_page
```

The first command generates `frontend/pm10-report.html`, including the
leaderboard. The second rebuilds the evidence explorer linking to it. The
historical comparison uses only the three pinned PM10 bundles' tune rows:
fit the starter's median offset separately per site on 19–22 December, then
compare raw hourly readings and corrected predictions on 23–24 December 2026
UTC. The competition miners saw those days, so their corrections are **not**
tested on them. MAE is the mean absolute difference from RIVM over matched
hours. Corrected values use the starter's non-negative, two-decimal output.
An alert means an hourly value at or above 190 µg/m³; without a corresponding
reference event we cannot evaluate missed alarms. The report is not a
fitness certificate or proof of UK site performance.

The builder never imports Actions artifacts automatically. After checking
the run, checksum, underlying observations and every score, stage a **complete**
approved `review/wave-1/` or `review/wave-2/` directory under
`submission/reviewed-waves/` (not under the frozen inputs). Each must contain
the exported `aggregate.json` and each `<round>/score.json`. Do not stage
the database or publish unreviewed diagnostic logs. Run the builder again.
It checks the timing, coverage and sensor identities, replays the validator
against the saved reveals and compares the recomputed aggregate. This
verifies internal consistency, not the origin of the archived measurements.
Incomplete or inconsistent reviews fail the build; never deploy a stale page
after a failure. Without a reviewed export the corresponding wave remains
unranked. Proposed weights are not proof of a chain transaction.

## Regime-robustness appendix

After a wave has been reviewed and staged under `submission/reviewed-waves/`,
build the offline diagnostic appendix from `backend/`:

```bash
.venv-subnet/bin/python -m aeroloop_subnet.regime_analysis \
  --path ../submission/reviewed-waves/wave-2 \
  --out ../submission/evidence/regime-robustness-wave2-YYYYMMDD.json
```

`--path` may be repeated and may point either at one scored round directory
or at a wave directory containing scored rounds. The report covers humidity
and reference-concentration regimes, days since tune cutoff, operator-selected
threshold-event counts, and a fixed tune-fraction ablation using only
repository-controlled baseline strategies. It is post-scoring evidence only:
it does not alter the frozen inputs, miner credit, weights, or chain state.
The writer fails closed if the output exists; pass `--replace` only when
intentionally regenerating the same artifact. If no reference observations
cross the selected threshold, the report says `not_evaluated_no_reference_events`
rather than implying alarm performance.

## What the scheduler does

`aeroloop_subnet.validator_scheduler` reads a plan file
(`aeroloop_subnet/pilot-waves.json`) listing enrolled waves. Each wave pins:

- `id` — stable wave identifier;
- `source` — directory of frozen round bundles (resolved relative to the plan);
- `miners` — the roster file the wave was collected against;
- `holdout_day` — the UTC scoring day;
- `weather` — expected weather mode;
- `rounds` — `{round dir name: pinned pretruth SHA-256}`.

Before each due attempt the scheduler re-validates every frozen input (anchor
proof, roster, timing, weather, pin). Once the holdout window has closed it
runs one isolated scoring attempt **on temporary copies** — source bundles are
never written to. Results land in a dedicated SQLite file.

> **Note:** the presence of workflow or timer files does not prove activation.
> Check the latest Actions run or the host's timer and journal. Both require
> the frozen bundles under `submission/`; the default Fly image omits them.

### Statuses

`WAITING_FOR_TRUTH` → `READY_TO_SCORE` → `RETRY_PENDING` (incomplete archives
or scorer error, up to 8 attempts, 30 min apart) → terminal
`AWAITING_APPROVAL` (nonzero weights proposed), `NO_POSITIVE_IMPROVEMENT`
(all-zero weights — no proposal worth committing), or
`MANUAL_REVIEW_REQUIRED` (plan drift, guard failure, retry cap). Terminal and
manual-review waves are never re-run automatically.

## Commands

All from `backend/` with the isolated subnet environment:

```bash
# Inspect the plan now — no database, no writes, no network beyond local files
.venv-subnet/bin/python -m aeroloop_subnet.validator_scheduler --dry-run

# One scheduler pass (used by cron)
.venv-subnet/bin/python -m aeroloop_subnet.validator_scheduler \
  --tick --db ../data/pilot-scheduler.db

# Read-only status: last error, attempts, scored rounds, retry time, next action
.venv-subnet/bin/python -m aeroloop_subnet.validator_scheduler \
  --status --db ../data/pilot-scheduler.db

# Stage one wave's scores + attempt reports into a NEW directory for review
.venv-subnet/bin/python -m aeroloop_subnet.validator_scheduler \
  --export wave-1 --db ../data/pilot-scheduler.db --out ../data/review/wave-1
```

Keep the scheduler DB under `data/` — `data/*.db` files are gitignored and it
is durable scheduler state, not evidence. Export review directories under
`data/review/`, which is also gitignored. `--status` and `--export` open the
database read-only.
`--export` creates an exclusive new directory and refuses to write anywhere
inside a wave source directory; exported `aggregate.json` is **staging for
manual review** — it is not submitted, published or final.

Exit codes: `0` clean, nonzero on errors or when any wave is in
`MANUAL_REVIEW_REQUIRED` — wire that to your alert channel.

## Cron

External scheduling only; the scheduler registers nothing itself. Example —
one pass every 15 minutes, absolute paths:

```cron
*/15 * * * * cd /path/to/aeroloop/backend && .venv-subnet/bin/python -m aeroloop_subnet.validator_scheduler --tick --db /path/to/aeroloop/data/pilot-scheduler.db >> /path/to/aeroloop/data/scheduler.log 2>&1
```

Each per-wave attempt runs inside a `BEGIN IMMEDIATE` transaction, so two
overlapping cron invocations cannot double-score; a killed tick rolls back and
the next tick resumes from the last checkpoint.

## Downtime and approval handling

- Missed ticks are harmless: `next_attempt` timestamps only delay work, never
  skip it permanently.
- `MANUAL_REVIEW_REQUIRED` means a human must look: plan changed after
  enrolment, a frozen input no longer matches its pin, retries exhausted, or a
  scoring error repeated. The checkpoint and attempt reports are preserved in
  the DB for exactly that review.
- `AWAITING_APPROVAL` is where the operator inspects the exported proposal and
  decides whether to run the separately-approved weight-submission step.
  The scheduler itself holds no wallet and performs no chain operations.

## Dedicated Linux worker (prepared, NOT activated)

The scheduler is packaged for a dedicated Linux host that runs it under
systemd — a oneshot service plus a 15-minute timer. **Pick one trigger:
either the timer or your own cron, never both at once.** Nothing in this
repository is enabled; the units and packaging exist so an operator can
review and install them deliberately after approval. No remote host is
allocated yet.

- `ops/aeroloop-scheduler.service` — `Type=oneshot`, `DynamicUser=yes`, state
  under `/var/lib/aeroloop-scheduler`, hardening (`ProtectSystem=strict`,
  `ProtectHome=yes`, `PrivateTmp`, `NoNewPrivileges`). Runs `--tick` only; it
  holds **no wallet and no coldkeys** and performs no signing or chain writes.
- `ops/aeroloop-scheduler.timer` — `OnCalendar=*-*-* *:00,15,30,45:00 UTC`,
  `Persistent=true`.
- `backend/requirements-scheduler.txt` — only the four direct deps
  (fastapi, pydantic, httpx, openai); **no Bittensor SDK**.

### Build the package (source checkout only)

```bash
bash scripts/package-scheduler.sh /tmp/worker.tar.gz
```

The script allowlists the scheduler modules, both systemd units and the frozen
wave inputs named by `pilot-waves.json` (rosters plus `round.json`,
`pretruth.json`, `chain-anchor.json` per round; the `chain-recovery.json`
receipt is packed only where it exists — the one recovered wave-2 commitment),
and re-verifies every `pretruth.json` against its pinned SHA-256 before packing.
It refuses symlinks, non-regular files and existing archives, and prints the
archive size and SHA-256 — record that digest before copying.

### Installation (operator only, after approval — do not run from this repo)

These steps are the operator's checklist on the worker, not commands to run
here:

```bash
# on the worker, as root — verify the archive BEFORE unpacking
set -eu
printf '%s  worker.tar.gz\n' "${EXPECTED_SHA256:?set this to the recorded digest}" | sha256sum --check -
umask 022
mkdir /opt/aeroloop-scheduler          # fresh path: no overlay onto an old release
tar -xzf worker.tar.gz -C /opt/aeroloop-scheduler
cd /opt/aeroloop-scheduler
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-scheduler.txt
(cd backend && ../.venv/bin/python -m aeroloop_subnet.validator_scheduler --dry-run)   # sanity check
install -m 0644 ops/aeroloop-scheduler.service ops/aeroloop-scheduler.timer /etc/systemd/system/
systemd-analyze verify /etc/systemd/system/aeroloop-scheduler.service /etc/systemd/system/aeroloop-scheduler.timer
systemctl daemon-reload
systemctl enable --now aeroloop-scheduler.timer
```

`/opt/aeroloop-scheduler` (including `.venv`) must be readable by the
`DynamicUser` the unit allocates. Check the timer and runs with
`systemctl list-timers aeroloop-scheduler.timer` and
`journalctl -u aeroloop-scheduler.service`; stop it with
`systemctl stop aeroloop-scheduler.timer && systemctl disable aeroloop-scheduler.timer`.
To upgrade, stop the timer and wait for any active service run to finish
before replacing the release at the same path — keep
`/var/lib/aeroloop-scheduler` (the state directory) untouched.

### Inspecting state on the worker

The service runs with `ProtectSystem=strict`, so the DB lives in
`/var/lib/aeroloop-scheduler/` (mode 0700, dynamic-user owned) — an authorised
operator with read access to that directory inspects it from `backend/`:

```bash
cd /opt/aeroloop-scheduler/backend
# read-only status and exclusive export (operator, on the worker)
../.venv/bin/python -m aeroloop_subnet.validator_scheduler \
  --status --db /var/lib/aeroloop-scheduler/waves.db
../.venv/bin/python -m aeroloop_subnet.validator_scheduler \
  --export wave-1 --db /var/lib/aeroloop-scheduler/waves.db \
  --out /var/lib/aeroloop-scheduler/review/wave-1
```

Exported proposals remain **staging for manual review** — nothing is
submitted or published automatically.

## Proposed daily challenges (January 2027 — NOT active)

`aeroloop_subnet.daily_challenges` proposes a recurring cohort for 5–11
January 2027 on the three enrolled SDS011/RIVM pairs. This is **proposed, not
active**: nothing is enrolled, scheduled or fetched without an approved
operator trigger.

- Calendar: seven days, six rounds per day (3 sensors × PM2.5 + PM10).
- Training: one common six-day window, 28 December–2 January inclusive, after
  the wave-2 holdout ends — shared across the whole cohort so no pilot or
  campaign holdout ever enters a fit.
- Timing: preparation may start at 03:00 UTC on the day before each holdout
  and must finish before the 20:00 response deadline (exclusive).
- `python -m aeroloop_subnet.daily_challenges` prints the proposed calendar
  (read-only); `--prepare` is the single external daily trigger, run only
  after approval. It stages batches under `data/review/daily-challenges/`
  atomically — never inside frozen wave source directories — and refuses
  symlinked staging, existing batches and missed deadlines.
- Each `open_round` call requalifies ≥75% aligned coverage per round; any
  failure stops the whole batch and leaves no partial directory.
- Still manual and separate afterwards: roster approval, exact chain
  discovery, authenticated collection, unused-channel allocation, anchoring
  before the deadline, and a distinct validator plan after freezing. No
  GitHub workflow or existing wave directories are modified by this.
