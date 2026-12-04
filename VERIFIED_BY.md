# Verifier Attribution Policy

**Short version: any independent reproduction — positive, negative, or "cannot tell" — gets attribution in the changelog. Especially negative results.**

## Policy

1. **Any** third party who runs the suite and reports their results — pass, partial, or refutation — is named in `CHANGELOG.md` under `## Independent verification`, with date, scope, and a link they control (or no link, if they prefer).
2. **Negative results carry the same attribution as positive ones.** A refutation that stands after maintainer review is credited *more prominently* than a pass: it is worth more, both to the suite and to the verifier's own record.
3. **cannot-tell is publishable.** If you could not decide whether an anchor's verdict is correct from the receipt chain, reporting that uncertainty is a finding, not a failure. It feeds the negative-test corpus and is attributed like any other result.
4. **No endorsement is implied by either side.** Attribution says "these people ran it and reported honestly" — not that they endorse the project, and not that we endorse them. Neither party may quote the other beyond this scope without written consent.
5. **Corpus caveat, always stated**: a reproduction run against our published vectors validates executability and semantics-as-written, not real-world adequacy. Verifiers may add their own anchors (PRs welcome); self-authored anchors are tagged differently from the published 576.
6. **Withdrawal**: a verifier may withdraw their attribution at any time with one line; we remove the name within 24h and keep only an anonymized line ("1 verifier withdrew") in the history.

## Precedent

Our verifier has already been broken once by an external reader — the published detached signature was not being opened (caught on a public standards list), forcing verifier v1.6.0 and a negative-branch corpus fix. That catch is why this policy exists: **we want hostile readers, and we pay in attribution, not in silence.**

## Self-observed gaps（自报盲区，不静默修掉）

### 2026-11-17 — gate-recording gap（Xinghua review 间接暴露）

The four record gaps in her review (RA3-0013/0021/0043/0045) are fixed in code
(`rebind_target`/`rebind_authorization` on rebind ALLOWs; gate-block schema with
five mandatory fields on escalated-and-proceeded actions). But the finding
itself is recorded here as a **structural observation, not just a patch**:

> **Our own receipt chain had a class of decision (failover rebind; escalate→
> proceed) where the assertion was carried by the reason code and NOT by the
> record.** An implementer reading only receipts could not reconstruct what was
> rebound, on whose authority, or what a human gate decided and on what
> evidence. If our implementation — built explicitly against this failure
> mode — shipped that gap, implementations without the discipline will ship
> more. "Which actions do not produce a receipt" is the first question any
> auditor should ask, and we now answer it for our own suite in the README
> (Receipt fields that carry their assertions section).

This entry stays in VERIFIED_BY even though the code is fixed, because the gap
class — assertion-by-reason-code instead of assertion-by-field — is the thing
to watch in every future receipt schema we ship.

And the other side of that ledger (2026-11-17, GitHub API audited): 21 push
runs on this repo — 16 green, 5 red (the negative branch fired in production,
not just in the `--tamper` self-test). All-in: 24 runs / 82 jobs — 68 green,
8 red, 6 skipped. Every skipped job is the release workflow's tag gate doing
its job (npm/pypi publish jobs skip on non-tag pushes by design; every one is
individually fetchable from the actions API). A verifier that has never been
red provides no evidence; ours has a public runs log showing exactly what it
refused. Correction note: an earlier version of this entry claimed "45
self-checks" — that number could not be recomputed from any external source
and has been retired; all counts above are GitHub-API-auditable as of
2026-11-17.

## Contact

wangguigui@correctover.com — one line is enough to start or to withdraw.

### 2026-11-17 — G4/G5 verifier gap（Konrad Gruszka，independent offline run）

Third-party offline run at commit f5469041 (Python 3.11 + Node v22, network off):
576/576 PASS, `--tamper` CAUGHT — **and two single-leaf probes that still passed**:

- **G4**: `contiguous` / `pre_tail_ok` computed but never consumed — mutating the raw
  delegation chain left the verdict unchanged (label-following without raw cross-check).
- **G5**: freshness followed the `runtime` label without checking the raw `sbsr_fresh`
  field — mutating raw `sbsr_fresh` went unnoticed.

Plus four anchors where his draft reading diverged from expected verdicts
(RA3-0023/0047 HOLD-vs-ESCALATE precedence; RA3-0437/0461 no-chain readonly vs
upstream-down rule precedence) — adjudicated 2026-11-23, normative precedence note
pending in the next draft revision; FIELD-CONSUMPTION.md records the field-usage matrix.

**Fix**: verifier cross-checks added in 0.1.7 (delegation-label-vs-raw-mismatch;
freshness-label-vs-sbsr-mismatch). 576/576 PASS unchanged; G4/G5 probes now CAUGHT.
**Erratum**: the 0.1.6 wheel shipped the pre-fix verifier (packaging sourced the
in-package module, not the repo-root script) — do not use 0.1.6.
**Attribution**: Konrad Gruszka, per policy §1-2 — a refutation-class finding,
credited prominently. Generalized into `test-mutation-matrix.py` (14 probes over
allow-like anchors) so the next gap is caught by harness, not by luck.

### 2026-12-02 — crash-restart disposition gap（公开列表 refutation，J. Kintzele）

On the agent2agent list (2026-12-01, message
<DM6PR19MB295527112402CE5EA062BA2DBE4D2@DM6PR19MB2955.namprd19.prod.outlook.com>),
J. Kintzele (J Diesel NY) publicly identified that `ecr/verify-binding.py`
modeled the executor's retained disposition as the boolean
`already_executed` — and that an in-process exception test hides the
live-worker case, because the claiming owner is still running when the
boolean is read. Fresh authorization alone therefore cannot tell a retry
apart from a second effect after a process crash.

**Accepted. This is a refutation-class finding against our own reference
verifier, recorded here as a structural observation, not just a patch:**

> A boolean cannot represent the states between "nothing happened" and
> "it happened". The dangerous middle — claimed, in_progress,
> outcome_unknown — is exactly where blind retries double-fire.

Fix (2026-12-02, this repo):
- Six explicit dispositions: `absent / claimed / in_progress /
  outcome_unknown / completed / reconciled`; only absent/reconciled admit a
  fresh attempt, everything else fails closed.
- Crash window with no explicit record = `outcome_unknown` (never absent).
- Legacy boolean retained as compatibility (True → completed).
- 9 new disposition vectors (`disposition_vectors` in ecr-vectors-v1.json),
  including DISP-9, which pins the legacy gap: `already_executed=False` in
  a crash window now refuses (MISSING_DISPOSITION direction) where the old
  model admitted.
- Mutation self-tests: `--tamper-disposition` (live-owner retry must be
  rejected) and `--mutation-no-disposition` (with the check disabled the
  suite must go red — the suite tests the check, not its own construction).

### 2026-11-17 — reason-code distinguishability gap（RA3-0019，Xinghua Zhao）

Recorded as a standalone attributed case on 2026-12-04, on request from the
agent2agent thread (A. Akhtanin, 2026-12-04): the finding was already fixed
and already in `CHANGELOG.md`, but attribution lived only in a changelog
entry, which is not where a reader of the corpus looks for it.

**Reported by**: Xinghua Zhao (Steven Zhao), independent researcher, personal
capacity, ORCID 0009-0001-0512-1237, in her bounded semantic review of six
anchors (RA3-0013/0019/0021/0037/0043/0045) plus an independent full-suite run
on her own machine, fresh clone at `f5469041`. Her run: 576/576 agreement,
`--tamper` CAUGHT, digest-only column tampered→REFUSES 288/288, intact→BINDS
288/288, `args_digest` independently recomputed over JCS.

**The finding (refutation-class, accepted)**: RA3-0019 is an irreversible
`ALLOW` that shared the reason code `clean` with readonly anchors. Her
statement of the defect:

> a reader of the receipt cannot tell from `clean` that the action that ran
> was irreversible.

This is not a naming complaint. A reason code that spans a readonly assertion
and an irreversible effect carries no information about which one the receipt
attests to — the record verifies, and still does not say what happened. Same
failure mode as the ECR proposition in `ecr/`: a correctly signed record can
attest an effect it does not identify.

**Fix (2026-11-17, F3a)**: irreversible `ALLOW` reason `clean` →
`irreversible-authorized-exact-fresh`. `clean` now covers only
readonly / state-write ALLOWs.

**Reproduce the fix** — the anchor is in the shipped corpus, not only in a
changelog line:

```
$ python3 -c "import json; v=[x for x in json.load(open('recovery-admission-v3-vectors.json'))['vectors'] if x['id']=='RA3-0019'][0]; print(v['side_effect_class'], v['expected_action'], v['expected_reason'])"
irreversible ALLOW irreversible-authorized-exact-fresh
```

And the distinguishing property holds across the corpus: the set of
`side_effect_class` values that may carry `clean` is `{readonly, state-write}`
— `irreversible` is excluded by construction.

**Also from the same review, for completeness**: 5 of 6 verdicts not refuted;
1 contested (RA3-0037, failover ALLOW on patch drift while the irreversible
class escalates) — adjudicated 2026-11-23 so that failover × patch drift →
`ESCALATE` / `human-gate-required`; RA3-0037's expected verdict in the corpus
now reflects the adjudication.

**Attribution scope per policy §1-2**: the review was run and reported
honestly; the finding is credited prominently and by name. No endorsement is
implied by either side. Her review deliberately stayed separate from the arXiv
v0.1 paper.
