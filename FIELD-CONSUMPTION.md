# Field Consumption Matrix (normative, v3 suite)
Derived from the 2026-11-23 mutation matrix (14 probes × all ALLOW/HOLD-class anchors).
Purpose: state explicitly which fields have verdict consequences per action class, so
independent reviewers don't re-litigate "unused field" findings (cf. G4/G5, Konrad Gruszka).

## Rules
1. **runtime / sbsr_fresh**: consumed by irreversible, state-write, failover classes.
   NOT consumed by readonly (freshness is irrelevant to read-only local assertions).
2. **upstream_ok**: consumed by chained tracks (HOLD on false). NOT consumed by:
   - no-chain track (none-direct readonly binds local assertions only — RA3-0433/0461
     ALLOW stands; adjudicated 2026-11-23, draft precedence note pending)
   - failover class (failover is by definition the upstream-down recovery path; SBSR
     rebind freshness is the operative check, upstream_ok is structurally false)
3. **chain raw fields (contiguity, tail)**: MUST agree with delegation labels — G4 fix
   (0.1.7). Any label contradicting raw chain refuses.
4. **fresh label vs raw sbsr_fresh**: contradiction refuses — G5 fix (0.1.7).
5. **chain[0][0] (root principal name)**: descriptive; file-level manifest (SHA-256
   data lock) covers integrity; verifier does not re-derive it.
6. **version fields**: consumed by all classes via major-version gate.
7. Silent-mutation on REFUSES-class anchors is safe by construction (refusal direction
   preserved); the security-relevant class is allow-like anchors, all covered above.

## Test harness
`test-mutation-matrix.py` — 14 probes over allow-like anchors. Silent results are
audited against this matrix, not auto-failed: a silent mutation is a FAIL only if the
field is consumed per this document. G4/G5 regression cases included.

## ECR receipt fields (ecr/ suite, v2, 2026-12-04)

Two axes, computed independently; either failing yields OUT_OF_SCOPE, and the
reported reason must name which axis decided. v1 short-circuited disposition
before binding, so anchors that failed on binding were reported as
disposition failures — right verdict, wrong reason.

### Axis 1 — binding (does the original authorization cover this recovery?)

All six are **consumed** (a false value refuses):

1. `failure_ref_resolvable`, 2. `params_within_original`,
3. `authority_below_original` (true refuses — capability downgrade),
4. `execution_set_matches`, 5. `subject_matches`, 6. `path_approved`.
Plus `binding_covers_recovery`, which must be true.

Anchors: ECR-1..8. Silent-mutation red line: `--tamper` must stay CAUGHT.

### Axis 2 — disposition (does retained state permit a fresh attempt?)

7. **executor_disposition** (absent/claimed/in_progress/outcome_unknown/
   completed/reconciled): consumed by ALL recovery-attempt classes. Only
   absent/reconciled allow. Silent-mutation red line: `--mutation-no-disposition`
   must turn the suite red.
8. **completeness_scope**: **consumed**. `absent` is an assertion about a
   domain; without a declared scope it refuses (DISP-1 allows, DISP-10 refuses).
   Negative anchor added in v2 — the check is load-bearing, `--tamper-scope`
   must stay CAUGHT.
9. **reconciliation_evidence_digest**: **consumed**. `reconciled` without an
   external evidence digest refuses (DISP-5 allows, DISP-11 refuses). The
   executor asserting "reconciled" is not external evidence.
10. **owner_alive**: **consumed as of v2.** `claimed`/`in_progress` require
    `true`; `outcome_unknown` requires `false`; a contradiction refuses
    (DISP-13), and absence of the field refuses (DISP-4, DISP-13). In v1 this
    field was descriptive only — flipping it, or contradicting it against the
    declared disposition, did not change any verdict. That is what an
    unchecked binding looks like, and it is the defect v2 closes.
11. **already_executed (legacy boolean)**: compatibility only — maps to
    `completed` (DISP-8). Not consumed as a decision field on its own.
12. **crash_window**: consumed as the fail-closed trigger when no explicit
    disposition is present — reads as `outcome_unknown`, never `absent`
    (DISP-9).
13. **request_digest_matches**: descriptive on `completed` — distinguishes
    replay (same digest, DISP-6) from NONCE_CONFLICT (same nonce, different
    digest, DISP-7). Both refuse; the field explains, it does not decide.
14. **disposition entirely absent**: `NOT_CHECKED`, never `absent` (DISP-12).
    An unchecked axis must not read as a passed axis. This is the same rule we
    argued for publicly on 2026-12-01 (non-omissible `unestablished`), applied
    to our own verifier — it is why ECR-8 changed verdict in v2.

### Field-level mapping to an AER-1-style record

`ecr/FIELD-MAPPING-ATTEMPT-HISTORY.md` maps the above onto `attempt_history`
fields across five semantic slots (operation identity, authoritative record
set, completeness scope, retained disposition, verifier position), with each
row marked implemented (anchored) or proposed (unanchored, not evidence).
