# Verify a prediction

Every prediction is **committed when it is saved**. At save time the
backend builds a canonical JSON payload (sorted keys, no spaces) containing the
station, timestamp, predicted value, strategy, inputs and a `committed_at`
UTC stamp, and stores its SHA-256 as `commit_hash` plus the exact payload
string. `GET /commitments/prediction/{id}` re-hashes the stored payload and
reports `hash_matches`, the reading that arrived later, and
`reading_recorded_after_commit` (reading `recorded_at` > `committed_at`).

`committed_at` is **self-reported** by the AeroLoop server — by itself it
proves nothing. What is publicly provable is *"this exact prediction existed
by `<anchor time>`"*: once the day's Merkle root is confirmed on Base, the
block timestamp (`existed_by`) is a third-party bound, and once the
OpenTimestamps receipt upgrades, the Bitcoin block is another. A verifier
then compares that bound with when the truth became public — LAQN ratified
readings are published days later, so **daily anchoring is sufficient for
ratified-truth audits, but cannot prove a same-day forecast**.
`target_after_existed_by` reports whether the prediction's target timestamp
postdates the anchor bound (i.e. it provably predated the hour it predicts).

Each `kind` says what the commitment means:

- `live` — predicted in real time, truth not yet published: the real claim.
- `simulated` — `/demo-day` offline pairs; labelled, never presented as live.
- `hindcast` — backfilled over already-ratified truth; the commitment records
  *when* the row was written, not a pre-truth guarantee.
- `uncommitted` — legacy rows predating commitments (hash fields NULL).

Daily, all un-anchored commits are folded into a Merkle tree —
`aeroloop-merkle-v1`: `leaf = sha256(0x00‖hash)`, `node = sha256(0x01‖left‖right)`,
last node duplicated on odd levels, leaves ordered by prediction id. The batch
record lands in `anchors/<date>.json` — the **published record**. The verify
endpoint rebuilds the proof from that file (not from mutable DB rows),
recomputes its root, and reports `published_root` plus `roots_consistent`
(published root == DB anchor root).

The root is anchored twice:

- **Bitcoin (OpenTimestamps).** `anchors/<date>.root` holds the 32 raw root
  bytes and is stamped with `ots stamp`; verify with
  `ots verify anchors/<date>.root.ots`. OTS commits to `sha256` of that file,
  i.e. to `sha256(root_bytes)`.
- **Base.** A self-send transaction carries calldata `"AEROLOOP1" + root` —
  check it on the explorer (`basescan.org` / `sepolia.basescan.org`) linked
  from `GET /anchors`. The same root can be anchored on more than one chain:
  the anchor view lists every chain's tx under `chains`, and `existed_by` is
  the **earliest confirmed** block time across them (a later mainnet tx never
  weakens a bound already proven on Sepolia).

## Live tournament proposals

`POST /tournament/live/commit` asks every proposer using only truth already
stored, then hashes a canonical payload per proposal —
`{"v":1,"kind":"live-proposal", tune_cutoff, tune_n, incumbent_version,
incumbent_params, proposer, model, uses_serv, analysis, params, prompt_sha256}`,
sorted keys, no spaces. `GET /tournament/live/{id}` re-hashes the stored
payload (`hash_matches`), and resolution scores the committed params only on
pairs whose timestamp is strictly after `tune_cutoff`. Failed proposer
attempts are stored with `commit_hash = NULL` and reported as
`kind = "failed-attempt"` — they are never presented as commitments.

Live proposals join the daily Merkle batch as leaves **after** the prediction
leaves (`live_commitment_id` instead of `prediction_id` in the published
record), so proofs published for earlier batches stay valid.

## Verification appendix

`GET /appendix/{uid}?species=PM25|PM10&format=json|html` returns one device's
audit as a standalone sheet: identity, reference site, window, daily averages,
EPA-style target checks, drift note, and the quality-filter counts. The JSON
carries `payload_sha256` — the SHA-256 of the canonical JSON payload with the
hash field itself excluded — so two copies can be compared byte-for-byte.
Whenever the reference is Breathe London, every rendering asserts the OGL v3
attribution.

