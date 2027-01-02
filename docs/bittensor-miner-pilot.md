# Miner pilot outreach and intake

The [pilot invitation](https://github.com/udirobert/aeroloop/issues/1) is open.
Use [X](https://x.com/trustfallxyz/status/2136715283628781768) and the
[HackQuest project checkpoints](https://www.hackquest.io/projects/AeroLoop)
for recruitment updates. These announcements are not evidence of independent
participation. Review new [intake issues](https://github.com/udirobert/aeroloop/issues)
and obtain explicit consent before any signed preflight.

The hook for invitations: **can your model beat the raw PM10 or PM2.5 sensor
on a day nobody has seen yet?**

## Facts to keep straight

- AeroLoop is a correction/validation subnet for environmental sensor series,
  live on Bittensor **testnet** NetUID 778.
- The public evidence is **ten commit-before-truth channel commitments** — a
  mechanism proof that responses existed before future data, not an accuracy
  benchmark.
- miner-a, miner-b and miner-c are **owner-operated** reference strategies.
  For the January cohort only miner-b occupies the AeroLoop team's single
  weight-bearing seat, running a seeded conservative variant rather than the
  exact public reference implementation; the others remain disclosed
  references/shadow baselines.
  The point of the pilot is independent operators with their own strategies.
- The starter miner is a small, CPU-only reference implementation — no GPUs
  needed. Miners customise `fit()` and `MODEL`, nothing else.
- The signed preflight runs **before** an applicant spends anything on
  registration — no chain fees are required until compatibility is proven.
- Testnet costs are real once registration happens: registration burns test
  TAO, axon publication costs a fee. **No rewards, emissions, or mainnet
  incentives are promised.**
- New miners join **future waves only**; frozen rounds are immutable evidence.

Links to share:

- Miner quickstart: https://github.com/udirobert/aeroloop/blob/main/docs/bittensor-miner-quickstart.md
- Evidence page: https://aeroloop.fly.dev/static/subnet-evidence.html

## Follow-up

Direct interested operators to the
[intake template](https://github.com/udirobert/aeroloop/issues/new?template=miner-pilot.md).
Use `"pending"` for the UID before registration. Never request private keys.
For the next checkpoint, distinguish enquiries, passed preflights, registered
operators and actual participation in scored rounds. Only report milestones
that have occurred.

Interested operators can also try the
[six practice cases](bittensor-miner-quickstart.md#try-the-six-practice-cases)
and comment on [issue #1](https://github.com/udirobert/aeroloop/issues/1) with
their preferred species and approach only. Do not count issue #1 interest as
enrolment.

### Proposed updates (not posted)

Both drafts are for after release and remain subject to approval.

```text
X reply from @trustfallxyz:

> Our CPU starter beat raw PM2.5 at 3/3 sites but lost on PM10 at all three. Can you do better? Try six historical cases offline, no wallet needed. Future rounds: testnet only, no rewards promised. https://github.com/udirobert/aeroloop/issues/1
```

```text
HackQuest progress outline (not a final submission):

- Link the six-case practice guide and the PM10 report.
- Separate historical results from pending forward rounds.
- Invite operators to comment on issue #1 before setting up an endpoint.
```

## Operator checklist

1. Target **3–5 independent operators**; enrol **at least two** independent
   miners in the first external wave (more is better — do not stop at two if
   more qualify).
2. Check replies to the pilot posts before sending further invitations.
3. Confirm independent operation, endpoint control and consent. Run the signed
   synthetic [preflight](bittensor-miner-quickstart.md#6-preflight-operator-run-synthetic-only)
   before the applicant spends any test TAO on registration.
4. After registration and axon publication, check the updated handoff against
   chain discovery. Enforce one weight-bearing seat per declared operator and
   add approved miners to future waves only.
