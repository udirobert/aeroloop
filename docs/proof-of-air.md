# Proof of Air — cinematic evidence layer

Status: current product surface. Canonical route: `/proof-of-air`; legacy
`/scene` redirects there and preserves the query string.

Proof of Air is AeroLoop's cinematic proof layer: modelled claims, delayed
reference truth, correction commitments, sensor audits, and the PM10 action
context made spatial and inspectable. It is not a forecast product, a sensor
sales page, or a compliance verdict.

## Modes

### London claim

London mode renders real OpenStreetMap city geometry, modelled CAMS/Open-Meteo
PM2.5 as wind-advected haze, station beacons, and signed-error wisps.

- The violet field is a modelled claim, not a measurement.
- Reference-evidenced error direction is visual: over-prediction rises and
  under-prediction falls.
- Rows from the synthetic demo path are a separate amber layer and are labelled
  **synthetic demo — not evidence**. They demonstrate mechanics only.
- The 24-hour weather-field scrubber is separate from the correction-memory
  tune/hidden-future split. They must not be merged visually as though they are
  the same time axis.

### Trust atlas

Trust-atlas mode is the city-independent evidence view. It currently renders
the Netherlands corpus most clearly.

- Outdoor listed sensors without a direct audit remain dim and **unrated**; no
  fitness is implied.
- Indoor sensor listings are excluded from the outdoor evidence layer.
- Directly audited sensors expose their audit status and verified direct
  evidence tier.
- Reference monitors are visually distinct.
- The spatial projection is median/quantile robust so one distant or erroneous
  listing cannot shrink the audited evidence cluster.
- A consistency tier is part of the product vision, but the current public
  scene does not infer indirect consistency: `consistent_sensors` remains zero
  until that evidence path exists.

### PM2.5 / PM10 species lens

The species selector switches the audit corpus. PM10 mode adds a labelled
**190 µg/m³ action-level context grid** for construction-dust interpretation.
The grid is visual context only; it is not a compliance determination.

PM10 public trust rows are transparently rescored from stored daily points
under the species-specific target band: completeness ≥75%, R² ≥0.70, slope
within 1.0 ±0.35, and NRMSE ≤30%. There is no PM2.5-style absolute-RMSE or
intercept test. Where this differs from the persisted row, the appendix and
scene disclose the original status and the recompute basis.

## Inspection and deep links

Inspectable stations and audit nodes open an evidence inspector with the
available provenance: truth source, commitment kind/hash, strategy, audit
metrics, caveat language, appendix links, dashboard links, and a copyable deep
link. Missing commitment metadata is displayed as missing rather than inferred.

Supported query parameters:

| Parameter | Meaning |
|---|---|
| `mode` | `london` or `atlas` |
| `species` | `PM25` or `PM10` (atlas evidence species) |
| `station` | London station id, for example `bloomsbury` |
| `subject` | audit subject uid, for example `sc%3A89661` |
| `field` | London field hour, for example `2026-12-30T05%3A00` |
| `theme` | explicit `light` or `dark` scene theme |
| `capture` | deterministic capture mode when `1` |

Examples:

```text
/proof-of-air?mode=atlas&species=PM10&subject=sc%3A89661
/proof-of-air?mode=london&station=bloomsbury&field=2026-12-30T05%3A00
/proof-of-air?mode=atlas&species=PM10&theme=light
```

The film can be started from the HUD. Its narrative is the proof loop — claim
→ reference truth → commitment → error → verdict — rather than ghost lore.

## Data contract

`GET /scene-state` returns the provenance-aware hydration payload:

- station predictions/errors joined to the exact reading source and prediction
  commit metadata;
- correction timeline and chronological tune/hidden-future split;
- sensor-audit evidence, audit daily points, reference metadata, and sensor
  listing nodes;
- integrity notes explaining what is evidence, what is modelled, and what is
  synthetic.

Machine verification remains in `/appendix/{uid}?species=...&format=json`, with
printable HTML at `format=html`. The scene links to those appendices rather
than replacing them.

## Capture mode

Capture mode is deterministic for video/still generation: `capture=1` hides the
HUD, disables idle drift, exposes `window.__proofScene`, and supports
`window.__capture.step(n)` / `window.__capture.render()`. It is an
implementation hook, not a public evidence surface.

## Guardrails

- Never upgrade synthetic rows visually or verbally into evidence.
- Never imply unrated listings are fit for purpose.
- Never describe the 190 µg/m³ action-level context as compliance.
- Never silently rewrite historical audit rows; disclose species-specific
  rescoring and the original persisted status.
- Keep rejected correction attempts visible as part of the evidence lineage.
