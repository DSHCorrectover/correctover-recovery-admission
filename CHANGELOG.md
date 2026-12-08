# Changelog

## Unreleased — docs only, no tag

`ecr/README.md` gains a **version navigation** table: what each tag's
`reconciled` predicate actually enforced, so a recomputer does not validate a
new claim against an old tag.

The load-bearing fact it records, measured rather than argued: on `v0.3.0`,
a receipt with `reconciled` + declared `completeness_scope` + evidence anchored
to the attempt + `reconciliation_outcome=confirmed_execution` returns
`('IN_SCOPE', 'authority-unchanged', 'PASS', 'ADMIT')` — it admits, and a second
attempt double-fires. The same receipt on `v0.4.0` returns
`('OUT_OF_SCOPE', 'reconciled-confirms-execution')`.

It also records that `59dd2cc` is a branch commit, not a tag, and that its
outcome gate only checked presence — so it must not be cited as the authority
for "reconciled is hardened".

No code change. `main` is one docs commit ahead of `v0.4.0`; the tag stays
immutable and its verifier is unchanged.

## 0.4.0 (2026-12-08) — three-way reconciliation outcome; `reconciled` is an absence claim

Corpus revision `v0.4.0`. Scope: `ecr/` only. RA 576 suite and the shipped
package are untouched.

### The defect

v0.3.0 anchored the reconciliation evidence to the attempt it discharges, but
left two holes on the same predicate.

**Hole 1 — `reconciled` never got the scope requirement that `absent` has.**
Both states make the same claim: *the effect did not land*. v0.3.0 required
`completeness_scope` for `absent` and not for `reconciled`. The rule does not
weaken because the absence was reached by investigating instead of by looking:

> Absence outside a stated scope decides nothing - that rule does not stop
> applying because the absence was reached by investigating instead of by
> looking.

**Hole 2 — `reconciled` names a process, not a result.** The verifier admitted
on the executor saying "I reconciled". A reconciliation has three possible
findings and only one of them clears the way for a fresh attempt:

| finding | what it means | correct verdict |
|---|---|---|
| `confirmed_execution` | the attempt did commit; the effect is in place | refuse — a fresh attempt double-fires |
| `inconclusive` | the investigation reached nothing | refuse — still `outcome_unknown` under another label |
| `proven_not_committed` | positive finding that nothing was committed | admit |

The previous predicate could not tell these three apart, so it admitted all
three. Evidence quality is irrelevant to the first row: a high-quality,
correctly signed, properly anchored proof of execution is the *strongest*
reason to refuse, not a reason to admit.

### The change

`reconciled` now passes four gates, in this order:

1. `completeness_scope` present → else `reconciled-without-completeness-scope`
2. `reconciliation_evidence_digest` present → else `reconciled-without-reconciliation-evidence`
3. `reconciliation_attempt_ref` present and equal to the receipt's own
   `attempt_ref` → else `reconciled-evidence-unanchored` /
   `reconciled-evidence-binds-other-attempt`
4. `reconciliation_outcome` present and equal to `proven_not_committed` → else
   `reconciled-without-reconciliation-outcome` /
   `reconciled-confirms-execution` /
   `reconciled-inconclusive-still-unknown` /
   `reconciled-outcome-malformed`

The admitted reason string is now
`reconciled-proven-not-committed-anchored-to-attempt`, so the verdict output
itself states which finding cleared the gate. The v0.3.0 string
`reconciled-by-external-evidence-anchored-to-attempt` is superseded — it was
accurate about anchoring and silent about outcome, which is exactly the defect.

### Anchors

Four new disposition vectors, each pinning one gate, each a single-variable
change against `DISP-5`:

| anchor | change from `DISP-5` | expected | reason |
|---|---|---|---|
| `DISP-5b` | drop `completeness_scope` | OUT_OF_SCOPE | `reconciled-without-completeness-scope` |
| `DISP-16` | drop `reconciliation_outcome` | OUT_OF_SCOPE | `reconciled-without-reconciliation-outcome` |
| `DISP-17` | outcome = `confirmed_execution` | OUT_OF_SCOPE | `reconciled-confirms-execution` |
| `DISP-18` | outcome = `inconclusive` | OUT_OF_SCOPE | `reconciled-inconclusive-still-unknown` |

`DISP-11` / `DISP-14` / `DISP-15` were completed with `completeness_scope` and
`reconciliation_outcome: proven_not_committed` so each still isolates exactly
one missing layer. `DISP-1`'s `reason_code` was corrected to
`fresh-attempt-absent-in-scope` to match what the code actually returns; the
verdict was always right, the label was not, and `verify()` only compares
verdicts, so nothing caught it. Total: 15 → 19 disposition vectors.

### Self-tests

Two new falsification floors, both required to go red:

- `--mutation-no-scope` strips `completeness_scope` from every receipt before
  the axis sees it → suite must go **RED**. If it stays green, no anchor
  depends on the scope gate and the gate is decorative.
- `--mutation-no-outcome` strips `reconciliation_outcome` → suite must go
  **RED**. If it stays green, `confirmed_execution` and `inconclusive` were
  never actually gated.

Both floors patch `disposition_axis` itself rather than rebinding a name the
code does not read. An earlier draft of `--mutation-no-scope` assigned a local
`disposition_allows` that nothing called: it reported "STILL GREEN (BAD)"
while in fact being a no-op, not a failing test. A falsification floor that
does not reach the code under test is worse than no floor.

`--tamper-disposition` was also tightened: the forged receipt must now be the
*strongest* form of `reconciled` (all four gates satisfied). Otherwise the
forgery is rejected by gate 1 and the rejection reason silently shifts from
"state-driven" to "missing field" — the test would pass while measuring nothing.

### Regression

- `ecr/verify-binding.py`: **8/8 binding + 19/19 disposition, STATUS: PASS, exit 0**
- `--tamper` CAUGHT · `--tamper-disposition` CAUGHT · `--tamper-scope` CAUGHT ·
  `--tamper-reconciliation` CAUGHT
- `--mutation-no-disposition` RED · `--mutation-no-scope` RED ·
  `--mutation-no-outcome` RED

### Provenance repairs (found while landing this revision)

Two defects in the frozen v1 layer, both caught by checking rather than by
assuming.

**1. The frozen v1 file had been rewritten.** `ecr/README.md` states that
`ecr-vectors-v1.json` is byte-frozen at sha256
`6d1e9462c7d48f071c8701fdb95c4b33b17505be1211bd9d615bb68fb0d834ec`. It was
not: an intervening revision (`59dd2cc`) had reformatted the file (1-space to
2-space indent), rewritten the suite `note` to describe v2 semantics, and added
`executor_disposition: absent` plus `completeness_scope: declared` to `ECR-8`.
The verdicts did not change — `ECR-8` is still `IN_SCOPE` /
`authority-unchanged` — but the file no longer hashed to the value the
documentation promised, and a frozen layer had acquired fields from the layer
above it. Both are provenance breaks regardless of whether any verdict moved.

Restored to the `5e8fe2e` bytes. The file hashes to `6d1e9462...` again and the
documentation claim is true again. A frozen layer means frozen: if v2 semantics
need to be expressed, they belong in `ecr-vectors-v2.json`, which is exactly
where the four new anchors went.

**2. The reproduction coordinate did not exist.** Four places told the reader to
`check out tag v0.1.6`. No such tag exists, locally or on the remote. Anyone
following that instruction would have failed at the first command, on a claim
about our own reproducibility.

Replaced with `9f04872` — the last revision of the v1 verifier, verified by
running it: `7 of 8 anchors are decided by recovery binding alone`,
`STATUS: PASS`. The coordinate is now a commit that exists and that has been
executed, not a tag that was never created.

### Closes

The "Still open" item from 0.3.0 — the three-way split of `reconciled` — is
closed by this revision. `ecr/README.md` "已知未闭合 一" is marked closed
accordingly.

---

## 0.3.0 (2026-12-08) — reconciliation evidence anchored to the attempt it discharges

Corpus revision `v0.3.0`. Scope: `ecr/` only. RA 576 suite and the shipped
package are untouched.

### The defect

v2 required `reconciled` to carry `reconciliation_evidence_digest` and admitted
on presence alone. A digest of *some* evidence proves *some* attempt was
reconciled; it does not prove **this** attempt was. An executor could take
attempt A's reconciliation evidence and assert `reconciled` on attempt B. Same
class as `absent` without `completeness_scope`: a claim about this attempt whose
evidence comes from outside this attempt.

### The change

`reconciled` now additionally requires `reconciliation_attempt_ref`, and that
ref must equal the receipt's own `attempt_ref`. The ADMIT reason becomes
`reconciled-by-external-evidence-anchored-to-attempt` — the verdict string
itself states that the anchor was checked.

- `reconciled` + evidence, no `reconciliation_attempt_ref` → `reconciled-evidence-unanchored`
- `reconciliation_attempt_ref` ≠ `attempt_ref` → `reconciled-evidence-binds-other-attempt`

### Anchors

- `DISP-5` gains `attempt_ref` + `reconciliation_attempt_ref` (equal) — the one lawful reconciliation.
- `DISP-14` (new): evidence + `attempt_ref`, no `reconciliation_attempt_ref` → OUT_OF_SCOPE / `reconciled-evidence-unanchored`.
- `DISP-15` (new): `reconciliation_attempt_ref` points at a different attempt → OUT_OF_SCOPE / `reconciled-evidence-binds-other-attempt`.

Four anchors now form the full ladder — `DISP-11` (no evidence) → `DISP-14`
(evidence unanchored) → `DISP-15` (anchored to the wrong attempt) → `DISP-5`
(anchored correctly). Each step has its own reason code.

### Self-tests

- `--tamper-reconciliation` (new): re-points `DISP-5`'s evidence at another attempt; the disposition axis must fall closed.
- `--tamper-disposition` (strengthened): the forged record on `DISP-3` (`in_progress`) now carries evidence **and** both refs — the strongest reconciliation a record can hold. It is still refused, which is what proves the anchor's OUT_OF_SCOPE is driven by the declared state and not by a missing field.

### Regression

- `verify-binding.py`: **8/8 binding + 15/15 disposition, STATUS: PASS, exit 0**
- `--tamper` CAUGHT · `--tamper-disposition` CAUGHT · `--tamper-scope` CAUGHT · `--tamper-reconciliation` CAUGHT · `--mutation-no-disposition` RED

### Still open

The three-way split of `reconciled` (`confirmed_execution` / `inconclusive` /
`proven_not_committed`) is **not** in this revision. v0.3.0 closes the anchor
layer only; the predicate still cannot tell a completed attempt from an
inconclusive investigation from a proven non-commit. See `ecr/README.md`
"已知未闭合".

**Closed by 0.4.0** — the three-way split is in, together with the
`completeness_scope` requirement that `reconciled` was missing. See the 0.4.0
entry above.

### Reading note for anyone citing v1

v1 and v2 agree on every binding verdict, including ECR-8 = IN_SCOPE. The
difference between v1 and v2 is not a verdict change but an admission-threshold
change: in v1 `DISP-1` was admitted without `completeness_scope` and `DISP-5`
without any evidence. Replaying v1 vectors under v2 or v0.3.0 semantics is not
a meaningful test. To reproduce v1 verdicts, check out commit `9f04872` (the last revision of the
v1 verifier) and run it against `ecr-vectors-v1.json` as it stands at that
commit.

---

## Independent verification

### 2026-11-17 — Xinghua Zhao (Steven Zhao), independent researcher, personal capacity · ORCID 0009-0001-0512-1237

- **Scope**: bounded semantic review of the six anchors the rule walkthrough left open (RA3-0013/0019/0021/0037/0043/0045), plus an independent full-suite execution.
- **Run (her machine, fresh clone @ `f5469041`)**: `verify-recovery.py` agreement **576/576**, `STATUS: PASS`; `--tamper` **CAUGHT**; digest-only column tampered→REFUSES **288/288**, intact→BINDS **288/288**; `args_digest` independently recomputed over JCS.
- **Findings**: 5 of 6 verdicts **not refuted**. 1 **refuted** (RA3-0019: an irreversible ALLOW sharing the reason code `clean` with readonly anchors — "a reader of the receipt cannot tell from `clean` that the action that ran was irreversible"). 1 **contested** (RA3-0037: failover ALLOW on patch drift while the irreversible class escalates — the table said both without saying which it means). Record gaps: failover rebind asserted without `rebind_target`/`rebind_authorization`; `ESCALATE` terminal for the table but not the world without a gate-block schema; the boolean `fresh` colliding with the `runtime` value `fresh`.
- **Disposition**: all findings accepted. F1 `fresh`→`sbsr_fresh`; F2 rebind fields added; F3a reason code `irreversible-authorized-exact-fresh`; F3b gate-block schema + verifier enforcement; RA3-0037 adjudicated to align with the irreversible class (failover × patch drift → `ESCALATE`/`human-gate-required`). Her full review: reviewer's copy; disposition commit referenced below.
- **Attribution scope per VERIFIED_BY.md**: attribution says the review was run and reported honestly; no endorsement implied by either side. Her review deliberately stayed separate from the arXiv v0.1 paper.

## Fixes

### 2026-11-17 — review-driven semantic fixes (F1–F3b + RA3-0037)

- **RA3-0019 (refuted, accepted)**: irreversible ALLOW reason `clean` → `irreversible-authorized-exact-fresh`. Reason distribution: `clean` now covers only readonly/state-write ALLOWs.
- **RA3-0037 (contested, adjudicated)**: failover is traffic-moving; fresh-but-patch-drift rebind now `ESCALATE`/`human-gate-required` (was `ALLOW`/`failover-sbsr-rebind`). Action distribution: ALLOW 15→14, ESCALATE 3→4. Failover targets are version-locked by policy; a non-version-locked target is a gate, not a pre-approval.
- **F1**: receipt boolean `fresh` → `sbsr_fresh` (the `runtime` dimension keeps the value `fresh`; one word, one predicate).
- **F2**: `failover-sbsr-rebind` ALLOW records now carry `rebind_target` + `rebind_authorization` (`approval_id`, `version_locked`).
- **F3b**: gate-block schema defined (`gate_id`, `gate_at`, `gate_decision`, `gate_evidence_digest`, `bound_args_digest`); verifier enforces completeness and re-binding when present (`gate-block-invalid`); positive + both negative cases tested.
- **Regression**: generator vs independent verifier 576/576 PASS; tamper CAUGHT; digest-only 288/288 + 288/288 unchanged.
## 0.1.7 (2026-11-23)
- **G4/G5 fix (Konrad Gruszka finding, 2026-11-17)**: verifier now cross-checks delegation labels against the raw chain and freshness labels against the raw `sbsr_fresh` field. Contradictory evidence REFUSES:
  - `delegation-label-vs-raw-mismatch` — `chained-valid` requires contiguous chain + tail match; `broken-chain`/`tail-mismatch` labels contradicting the raw chain refuse.
  - `freshness-label-vs-sbsr-mismatch` — a `fresh` runtime label contradicted by `sbsr_fresh=false` refuses (contradictory evidence never allows).
- Regression: 576/576 PASS (corpus unchanged), tamper CAUGHT, digest-only 288/288 + 288/288 unchanged. G4/G5 probes (single-leaf mutation of raw chain / sbsr_fresh) now CAUGHT.
- **Erratum for 0.1.6**: the 0.1.6 wheel shipped the pre-fix verifier (packaging sourced the in-package module, not the repo-root script). 0.1.6 should not be used; 0.1.7 is the corrected release. Verified end-to-end from the PyPI registry in a clean venv.

## Independent verification

### 2026-12-02 — J. Kintzele (J Diesel NY), public standards-list refutation

- **Scope**: public technical review of the ECR recovery-admission model on
  the agent2agent list (messages 2026-12-01), including a concrete mapping
  from their GRACE draft and MBX-RECEIPT-v1 executor store design onto our
  RA3-0019 questions.
- **Finding (refutation-class, against ecr/verify-binding.py)**: the
  boolean `already_executed` model hides the live-worker case; an
  in-process exception test cannot distinguish a legitimate retry from a
  second effect across a process crash. Full message:
  <DM6PR19MB295527112402CE5EA062BA2DBE4D2@DM6PR19MB2955.namprd19.prod.outlook.com>.
- **Disposition**: accepted in full. Six-state executor disposition
  implemented (absent/claimed/in_progress/outcome_unknown/completed/
  reconciled), fail-closed; 9 disposition vectors added; two mutation
  self-tests added (`--tamper-disposition`, `--mutation-no-disposition`).
  Details and rationale: VERIFIED_BY.md "crash-restart disposition gap".
- **Attribution scope per VERIFIED_BY.md**: attribution says the finding
  was reported honestly and publicly; no endorsement implied by either side.

## 0.2.0 (2026-12-04) — two-axis verifier; fail-closed reading applied to our own suite

Corpus revision `v0.2.0`. Scope: `ecr/` only. The RA 576 suite is unchanged
(576/576 PASS, tamper CAUGHT, digest-only 288/288 + 288/288), and so is the
shipped `recovery-admission` package.

### Independent verification — B. Zambo, second read (read-only, not executed)

- **Scope**: independent re-read of the ECR recovery-admission model after the
  2026-12-02 six-state change. He recomputed the receipt JSON hashes (agreement
  on the digests) and re-derived the two-axis counts: **14/17 agreement, 3
  divergent** — ECR-8, DISP-1, DISP-5.
- **His description of the divergence**: one shape — `verify-binding` judged
  IN_SCOPE while disposition was not established. He agrees with the
  fail-closed reading.
- **His classification of `owner_alive`**: same class as `retry_safe` — a
  carried field that can be changed, and can contradict the declared
  disposition, without changing the verdict. A binding that is not checked.
- **His observation on our coupling**: non-empty `unestablished` reported as
  "not checked" degraded the *reported* result for ECR-3..7 — model separated,
  derivation coupled. Verdict unaffected; a next-round reader would trip on it.
- **Boundary he drew explicitly**: the 34/34 run is ours, he read without
  executing; the upstream 576/576 and 8/8+9/9 are also our reports, because
  the harness is a reimplementation rather than an execution of upstream.
- **Disposition**: all three divergences accepted. He has said he will re-run
  his second read against the new pin.

### Independent verification — Brennan, first-hand read of upstream `fc74938` (read-only, not executed)

- **Scope**: first-hand code read of the upstream tree at **two distinct
  coordinates** — and *not* an execution of any suite on either side. He states
  the boundary himself: "a first-hand read from this side", not a run.
  - **`dc0ee582`** — byte-identical to `5604dad`. This is the **pre-fix**
    coordinate: both observation gaps are confirmed **present** here.
  - **`fc74938`** — the **post-fix** coordinate: all four repairs confirmed.
  - **Recording rule for this entry**: every conclusion below carries its
    commit. "Gap confirmed" belongs to `dc0ee582`; "gap fixed" belongs to
    `fc74938`. These are not contradictory findings about one version, and a
    later reader must not collapse them into one HEAD.
- **He withdrew his own earlier limitation.** The "claim before handler"
  restriction he raised on 2026-12-02 no longer applies, on the strength of
  Andrii's `a1372caf` test being a genuine control: a subprocess records the
  effect, fsyncs, and dies before receipt persistence; after restart the effect
  count is still 1, with `OUTCOME_UNKNOWN` + `retry_safe=false` retained. He
  says the restriction no longer applies to that test. A third party accepting
  our effect-control as valid evidence is worth more to us than any bug fix in
  this thread, and it is recorded with the same weight.
- **Confirmed at `fc74938`** (his words: "both TPV-005 open items on the
  cross-check script, the ECR-3..7 axis separation, and the sign-bit closure
  are confirmed"):
  1. **Observed-input provenance** — the cross-check no longer copies
     `UPSTREAM_PINS` as an observation; with `--ra-dir`/`--vdc-dir` it hashes
     bytes actually read from disk and reports expected vs observed (raw + LF
     normalised) alongside `matches_expected_pin` and `observed_git_head`.
     Mismatch → `pin_mismatch: true` and exit 2; `--allow-pin-mismatch` returns
     0 but keeps the marker.
     **Precision he added**: mismatch is judged on the raw hash, so a pure CRLF
     difference also raises `pin_mismatch: true`, recorded together with
     `crlf_only_diff: true`. That is the correct trade — a difference in bytes
     is a difference in bytes, and the secondary flag keeps the diagnosis
     recoverable.
  2. **Check-time unestablished** — `reconciled` + `proven_not_committed` passes
     through the same `_require_empty_unestablished` gate as `absent`; passing
     `unestablished: ["outcome"]` is retained and fails closed
     (`OUT_OF_SCOPE` / `disposition_outcome: "not_checked"`). The evaluator does
     not read `discharged_unestablished` — resolved items stay in history and
     never enter the gate.
  3. **Two-axis orthogonality** — `verifier_outcome` and `disposition_outcome`
     are derived from independent reason lists; ECR-3..7 report
     `verification_failed` + `not_checked`; the cross-check remains 14/17 with
     the same three divergences.
  4. **Sign-bit closure** — `_SMALL_ORDER_ENCODINGS` extended to 10 entries,
     including the two non-canonical x=0 sign-bit-set encodings, and the
     sign-stripped encoding is tested *before* `y >= p`. Both the public key and
     the signature `R` sit on the verification path.
- **Retention re-checked**: `fc74938` touches 4 files; the `5604dad` receipt
  (`eca8a3a6…`) and the rows contribution (`8755a663…`) are byte-identical in
  that tree — **the TPV-005 hashes still hold**.
- **Coverage boundary he raised unprompted**: the DISP-5 anchor carries no
  `reconciliation_outcome`, so it still takes the bare-`reconciled` branch and
  still diverges. The new `proven_not_committed` gate is exercised by the
  `fc74938` test fixtures, not by that anchor. **DISP-5 is therefore not
  resolved at the anchor level** — closing it requires replacing the anchor with
  one that carries `reconciliation_outcome`. Recorded as an open item, not as a
  fix.
- **Attribution scope per VERIFIED_BY.md**: a confirmation-class result, credited
  under the same policy as refutations. No endorsement is implied by either
  side. The confirmation is of the upstream tree, not of our corpus.

### Fixes — three distinct gaps, not one shape

Reading the receipts showed the three divergences are three different defects,
not one shape:

- **ECR-8**: the receipt carried only the four digest fields and **no
  disposition field at all**; `disposition_of` fell through to `absent` and
  admitted. An unchecked axis read as a passed axis — the same rule we argued
  for publicly on 2026-12-01 (non-omissible `unestablished`), violated by our
  own verifier. Now carries an explicit `executor_disposition` +
  `completeness_scope`; **the verdict changes** (IN_SCOPE → IN_SCOPE only via
  the explicit path).
- **DISP-1**: `absent` with **no `completeness_scope`**. Absence is an
  assertion about a domain; "nothing in host B" proves nothing about host A.
  Scope now required and consumed.
- **DISP-5**: `reconciled` with **no reconciliation evidence**. The threshold
  for `reconciled` must be higher than for `absent`; the executor asserting
  "reconciled" is not external evidence. `reconciliation_evidence_digest` now
  required.

### Structural change — two axes, independent verdicts

`binding_axis()` / `disposition_axis()` / `decide()`. Each axis reports its own
verdict (`PASS`/`FAIL`, `ADMIT`/`NOT_ADMITTED`/`NOT_CHECKED`); `decide()`
returns `(decision, deciding_reason, binding_verdict, disposition_verdict)`.
Either axis failing is OUT_OF_SCOPE, but the reason must name the axis that
decided. v1 short-circuited disposition before binding, so anchors that failed
on binding were reported as disposition failures.

`NOT_CHECKED` is a distinct value, not a synonym for either pass or refuse.

`owner_alive` becomes load-bearing: `claimed`/`in_progress` require `true`,
`outcome_unknown` requires `false`, contradiction or absence refuses.

### Negative anchors added (DISP-10..13)

None of these changes an existing verdict. Their purpose is to make the new
checks load-bearing — delete a check and the suite must go red:

- `DISP-10` `absent` without `completeness_scope` → OUT_OF_SCOPE
- `DISP-11` `reconciled` without `reconciliation_evidence_digest` → OUT_OF_SCOPE
- `DISP-12` disposition entirely undeclared → OUT_OF_SCOPE (`NOT_CHECKED`)
- `DISP-13` `claimed` + `owner_alive=false` → OUT_OF_SCOPE

### Self-tests

`--tamper` / `--tamper-disposition` / `--tamper-scope` (new) /
`--mutation-no-disposition` — all must stay CAUGHT / RED.

### Reproducibility

`ecr/ecr-vectors-v1.json` is byte-unchanged (sha256
`6d1e9462c7d48f071c8701fdb95c4b33b17505be1211bd9d615bb68fb0d834ec`). v1 verdicts
remain reproducible at commit `9f04872` with the verifier as it stood then.
`verify-binding.py` reads v2 only; there is no `--suite` switch, because
replaying v1 vectors under v2 semantics is not a meaningful test — ECR-8 is
precisely the anchor whose verdict v2 changes.

### Documentation

- `ecr/README.md` — v2 section: two-axis table, the three gaps, DISP-10..13,
  how to recompute v1.
- `ecr/FIELD-MAPPING-ATTEMPT-HISTORY.md` — **new**. Deliverable (a) offered on
  the agent2agent list 2026-12-01: ECR receipt fields × `attempt_history`
  fields across five semantic slots, each row marked implemented or proposed.
- `FIELD-CONSUMPTION.md` — ECR section rewritten for v2; the `owner_alive`
  entry previously stated the refusal direction did not depend on it, which is
  no longer true.
- `VERIFIED_BY.md` — RA3-0019 (Xinghua Zhao) recorded as a standalone attributed
  case; it had been credited only in this changelog, which is not where a
  reader of the corpus looks. Corrected on 2026-12-04: an earlier draft of this
  entry attributed it to J. Kintzele, who raised a different finding on the
  disposition axis.

### Known open

When `unestablished` is non-empty, v2 reports the two axes separately so a
binding failure is never given a disposition reason — but does not yet
propagate `unestablished` as a third axis. A reader can see which axis decided,
not why the disposition axis went unchecked. Reporting gap, not a verdict gap.
