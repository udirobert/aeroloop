# TimeNet / TSLM — frozen (2026-12-13)

Decision: **frozen for now** — no compute spend, no dataset rebuilds, no
fine-tuning runs. The existing connector and dataset stay as-is.

What exists and must keep working:

- `connectors/build_pm_sensor_audit.py --replace --describe` rebuilds the TimeF
  dataset (`aeroloop/pm-sensor-audit`) from `sensor_audits` into
  `connectors/registry/` (gitignored).
- Pair JSONs in `connectors/.cache` make rebuilds offline.
- Docs: [`connectors/README.md`](../connectors/README.md).

Why frozen:

- The audit corpus is the moat; TSLM fine-tuning is a downstream experiment.
- Deployment, outreach and the open tournament have higher near-term value.
- Training/publishing costs compute the project doesn't need to spend yet.

Unfreeze only when: (a) the live tournament is producing a steady stream of
anchored, resolved proposals, or (b) an external partner asks for a
domain-specific model. On unfreeze, first re-run the rebuild and diff against
the frozen dataset version.
