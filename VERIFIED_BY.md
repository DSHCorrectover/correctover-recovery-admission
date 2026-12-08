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

### 2026-12-04 — upstream `fc74938` first-hand read（Brennan，confirmation-class）

Recorded on request: "Guigui, for the corpus record: both TPV-005 open items on
the cross-check script, the ECR-3..7 axis separation, and the sign-bit closure
are confirmed at fc74938 on a first-hand read from this side."

**Scope boundary, stated by him**: a **read of the code, not a run of any
suite**. This is the same boundary B. Zambo drew for his second read, and it is
recorded the same way. It is a confirmation of the **upstream tree**, not of our
corpus, and not of our 576 anchors.

**Two coordinates — do not collapse them.** The read covers two commits, and
each conclusion belongs to one of them:

| commit | relation | what it establishes |
|---|---|---|
| `dc0ee582` | byte-identical to `5604dad` | **pre-fix**: both observation gaps confirmed **present** |
| `fc74938` | 4 files changed | **post-fix**: all four repairs confirmed |

"Gap confirmed" and "gap fixed" are not contradictory findings about a single
version — they are findings about two versions. Any later reader who merges
them into one HEAD will produce exactly the kind of record this file exists to
prevent: a receipt that verifies and still misstates what it attests to.

**Confirmed**:

1. **Observed-input provenance** — the cross-check no longer treats
   `UPSTREAM_PINS` as an observation input. With `--ra-dir`/`--vdc-dir` it hashes
   bytes actually read from disk and emits expected vs observed (raw + LF
   normalised), `matches_expected_pin`, and `observed_git_head`; mismatch →
   `pin_mismatch: true` + exit 2, and `--allow-pin-mismatch` returns 0 while
   keeping the marker. **Precision he contributed**: mismatch is decided on the
   raw hash, so a pure CRLF difference also trips `pin_mismatch: true`, with
   `crlf_only_diff: true` recorded alongside. Byte inequality is reported as
   byte inequality; the secondary flag keeps the cause legible. This is the
   behaviour we want — silently normalising the comparison away would recreate
   the original defect in a subtler form.
2. **Check-time unestablished** — `reconciled` + `proven_not_committed` passes
   the same `_require_empty_unestablished` gate as `absent`. Passing
   `unestablished: ["outcome"]` is retained and fails closed (`OUT_OF_SCOPE` /
   `disposition_outcome: "not_checked"`). `discharged_unestablished` is not read
   by the evaluator: discharged items are history, never gate inputs.
3. **Two-axis orthogonality** — `verifier_outcome` and `disposition_outcome` are
   computed from independent reason lists. ECR-3..7 report `verification_failed`
   + `not_checked`; the cross-check stays at 14/17 with the same three
   divergences. Separating the axes without decoupling the derivation would have
   changed nothing, so this is the substantive part.
4. **Sign-bit closure** — `_SMALL_ORDER_ENCODINGS` extended to 10 entries
   including the two non-canonical x=0 sign-bit-set encodings, and the
   sign-stripped encoding is checked **before** `y >= p`. Both the public key and
   the signature `R` are on the verification path. Checking order matters here:
   a `y >= p` test first would reject some inputs for the wrong reason and mask
   whether the sign-bit branch is reachable at all.

**The mechanisms, in his words** (recorded because a fix without the mechanism
is a patch, and a mechanism without the coordinate is a rumour):

- **Observed-input gap**: the script copied the `UPSTREAM_PINS` constant into
  the receipt; the vectors file read through `--ra-dir` was parsed and **never
  hashed**; and nothing anywhere compared the observed bytes against the pin's
  `ecr_vectors_v1_sha256`. The consequence is the one that matters — **you could
  change the input and change the agreement count while the receipt still
  reported the original fixture hash and commit**. The record attested a pin it
  had never read.
- **`unestablished` semantic gap**: the `absent` branch reads the list and
  blocks on it; the `reconciled` + `proven_not_committed` branch writes
  `PROVEN_NOT_COMMITTED` and **never consults the list** — so the same input
  returns `IN_SCOPE` + `verified` with an empty list. One list therefore means
  "current uncertainty" on one branch and "resolved history" on the other, with
  **no rule declaring the transition**. A reader cannot tell which meaning is in
  force from the record alone.
- **And the part that limits how much the second fix buys us**: the reference
  verifier at `edae114` **does not read the `unestablished` field at all**. The
  distinction currently lives only in the cross-check evaluator. Fixing the
  evaluator is necessary and not sufficient — until the reference verifier reads
  the field, the semantics are enforced in one place out of two.
  **Checked on our side, same day, same answer with a different cause**: the
  literal `unestablished` appears **zero times** in our code
  (`verify-recovery.py`, `ecr/verify-binding.py`, `recovery_admission/*.py`) and
  in **0 of 576** published vectors. We express the same rule through
  `disposition_axis()` returning `NOT_CHECKED` (never `absent`) rather than
  through a non-omissible list. Equivalent in intent, **different in surface** —
  which means a consumer moving between the two implementations cannot compare
  the two records field for field. That is a real interoperability gap, not a
  naming preference, and it is the same class as the rest of this file: the
  record verifies, and does not say the same thing on both sides.

**He withdrew his own earlier limitation.** The "claim before handler"
restriction he raised on 2026-12-02 no longer applies, on the strength of
Andrii's `a1372caf` test being a genuine control: a subprocess records the
effect, fsyncs, and dies before the receipt is persisted; after restart the
effect count is still 1, with `OUTCOME_UNKNOWN` + `retry_safe=false` retained.
He states the restriction does not apply to that test. **A third party
accepting our effect-control as valid evidence is worth more to us than any bug
fix in this thread**, and it is recorded with that weight rather than folded
into the fix list.

**S03 acknowledged sentence by sentence**: operation identity, completeness
scope, and disposition as profile extensions rather than single-implementation
receipt fields; receipt ID separated from operation K; current authorization
reported independently of prior ones; and a completed-or-unknown outcome not
becoming admissible because new authorization arrived. That last one is the
whole point of the six-state model, and it is now on record as agreed by a
reader who did not write it.

**Retention**: `fc74938` touches 4 files; the `5604dad` receipt (`eca8a3a6…`)
and the rows contribution (`8755a663…`) are byte-identical in that tree, so the
TPV-005 hashes still hold across the change.

**Coverage boundary he raised without being asked** — recorded as an open item,
not as a closed one: the **DISP-5 anchor carries no `reconciliation_outcome`**,
so it still takes the bare-`reconciled` branch and still diverges. The new
`proven_not_committed` gate is covered by the `fc74938` test fixtures, **not by
this anchor**. DISP-5 is therefore not resolved at the anchor level. Closing it
means replacing the anchor with one that carries `reconciliation_outcome`;
until then, "3 divergences" remains the honest count even though the code path
is fixed. A green suite that no longer exercises the fixed path is exactly the
kind of false comfort this file exists to prevent.

**Same defect class, found in our own shipped product the same day.** While
checking whether we were exposed to the sign-bit issue independently of
upstream, we found that `ccs-verifier` (PyPI v1.1.18) had **no small-order or
non-canonical encoding check at all** in `ccs_verifier_l1.py::verify_signature()`
— the 32 bytes went straight to `Ed25519PublicKey.from_public_bytes()`. Measured
against pyca/cryptography 46.0.5: that call accepts all six candidate encodings
(it checks length only), and a forged signature over arbitrary content verifies
against the non-canonical `ecff..ffff` key. Reproduced end to end against a real
`L1Receipt`: `verify_signature()` returned `True`. Fixed by decoding the point
and rejecting `y >= p`, failed `recover_x`, and `[8]P == identity` — a
completeness argument rather than an enumeration, because an 8-entry or 10-entry
blacklist is only as good as its author's memory. Post-fix: 10/10
small-order/non-canonical vectors rejected, 5/5 real signatures unchanged,
official suite 157 passed.

**Scope of that finding, stated honestly**: CCS L1 is a self-signed model — the
`public_key` is embedded in the receipt and covered by the signature — so *any*
key already self-certifies through `verify_signature()`. The small-order
encoding does not upgrade a receipt from unforgeable to forgeable. The real
exposure is narrower: a downstream that treats the embedded key as an identity,
a future external trust anchor, or a consumer calling
`verify_signature(public_key_bytes=…)` with a small-order key of their own. It
is recorded here because the class — a signature check that accepts a key it
should not — is the same class Brennan confirmed fixed upstream, and we had it
too.

**Attribution scope per policy §1-2**: confirmation-class, credited under the
same policy as refutations. No endorsement implied by either side. The
confirmation covers the upstream tree only.
