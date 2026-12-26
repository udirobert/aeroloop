# Validator operations — scheduled frozen waves

How the operator moves an explicitly enrolled wave from `WAITING_FOR_TRUTH` to
a reviewed weight proposal. This first scheduler phase **only observes pinned,
frozen plans**: it never opens rounds, never collects responses, never signs
anything, and never touches the chain. Collection, signing and weight
submission stay separate, manual, operator-approved steps.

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

> **Note:** the scheduler is not running anywhere yet — no cron is active. It
> needs a source checkout that includes `submission/` (the frozen bundles it
> reads); the default Fly image is not a scheduler host.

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
