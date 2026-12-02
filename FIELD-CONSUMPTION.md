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

## ECR receipt fields (ecr/ suite, 2026-12-02)

1. **executor_disposition** (absent/claimed/in_progress/outcome_unknown/
   completed/reconciled): consumed by ALL recovery-attempt classes. Only
   absent/reconciled allow; claimed/in_progress/outcome_unknown/completed
   refuse. Silent-mutation red line: disabling this check must turn the
   disposition suite red (`--mutation-no-disposition`).
2. **already_executed (legacy boolean)**: compatibility only — maps to
   `completed`. NOT consumed as a decision field on its own; a receipt
   carrying only the boolean in a crash window fails closed
   (treated as outcome_unknown, DISP-9).
3. **crash_window**: consumed as the fail-closed trigger when no explicit
   disposition is present (DISP-9). Not consumed when
   executor_disposition is explicit.
4. **owner_alive**: descriptive on claimed/in_progress/outcome_unknown
   anchors (evidence for the reason code); the refusal direction does not
   depend on it (all three states refuse regardless — fail-closed by
   construction).
5. **request_digest_matches**: descriptive on completed anchors —
   distinguishes replay (same digest) from NONCE_CONFLICT (same nonce,
   different digest). Both refuse; the field explains, it does not decide.
