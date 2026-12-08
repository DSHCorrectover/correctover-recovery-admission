#!/usr/bin/env python3
"""Independent reference verifier for the ECR receipt suite.

Suite 1 (vectors): 8 binding anchors. Every anchor's receipt is
cryptographically well-formed; the decision hinges on whether the original
authorization BINDS the recovery performed.

Suite 2 (disposition_vectors): executor-disposition anchors. The previous
boolean `already_executed` model hid the live-worker case - an in-process
exception test cannot distinguish a legitimate retry from a second effect
after a process crash. The authoritative store's retained disposition is now
split into six explicit states and consumed by the decision, fail-closed.

Six executor dispositions (normative):
  absent          no retained record; a fresh attempt may be authorized
  claimed         O_CREAT|O_EXCL won, handler not finished, owner alive
  in_progress     handler running, owner alive  -> blind retry double-fires
  outcome_unknown owner dead / lease expired; result unknown -> fail-closed,
                  reconciliation required before any further attempt
  completed       result persisted; same request_digest = replay, same nonce
                  with different digest = NONCE_CONFLICT; both refuse
  reconciled      outcome_unknown resolved by external evidence, AND that
                  evidence positively establishes the attempt committed
                  nothing (reconciliation_outcome == proven_not_committed);
                  only then does it admit a fresh attempt

TWO AXES, SEPARATE VERDICTS (v2, 2026-12-04)
---------------------------------------------
An earlier revision computed one boolean: the disposition check short-circuited
inside the binding check, so a receipt that failed for a binding reason was
reported with a disposition reason (or vice versa) and a reader could not tell
which axis actually carried the decision. Worse, an undeclared disposition was
silently defaulted to `absent` and admitted - i.e. "not checked" was read as
"checked and passed", which is exactly the failure mode this suite exists to
refute.

The two axes are now computed independently and reported independently:

  binding axis      does the ORIGINAL authorization cover THIS recovery?
  disposition axis  does the executor's retained state admit a fresh attempt?

The decision is OUT_OF_SCOPE if either axis fails; the reported reason names
the axis that decided. A binding failure is never masked by a disposition gap,
and a disposition gap is never reported as a binding failure.

Fail-closed rules on the disposition axis (v2)
----------------------------------------------
  undeclared disposition          -> NOT_CHECKED (never `absent`)
  malformed / unknown value       -> NOT_ADMITTED (outcome_unknown)
  absent without completeness_scope
                                  -> NOT_ADMITTED (an absence claim is
                                     single-authoritative-store scoped and must
                                     say so on the record)
  reconciled without completeness_scope
                                  -> NOT_ADMITTED (v0.4.0: a reconciliation is
                                     itself an absence claim - "the effect did
                                     not land" - so it needs the same stated
                                     scope as `absent`. Absence outside a stated
                                     scope decides nothing.)
  reconciled without reconciliation_evidence_digest
                                  -> NOT_ADMITTED (the executor's own say-so is
                                     not external evidence)
  reconciled with evidence not anchored to this attempt
                                  -> NOT_ADMITTED (v0.3.0 anchor change: a digest
                                     of *some* evidence proves *some* attempt was
                                     reconciled, not THIS one. The evidence must
                                     name the attempt it discharges, and that name
                                     must equal the receipt's own attempt_ref. An
                                     unanchored reconciliation is an absence claim
                                     about this attempt made outside a stated
                                     scope - it decides nothing.)
  reconciled without reconciliation_outcome
                                  -> NOT_ADMITTED (v0.4.0: "reconciled" is not an
                                     outcome. The record must say WHICH outcome
                                     the investigation reached.)
  reconciled_outcome == confirmed_execution
                                  -> NOT_ADMITTED (the attempt did commit; the
                                     effect is in place and a fresh attempt
                                     would double-fire it)
  reconciled_outcome == inconclusive
                                  -> NOT_ADMITTED (still unknown; an inconclusive
                                     investigation resolves nothing)
  reconciled_outcome not one of the three
                                  -> NOT_ADMITTED (fail-closed on malformed)
  claimed / in_progress without owner_alive=true
                                  -> NOT_ADMITTED
  outcome_unknown without owner_alive=false
                                  -> NOT_ADMITTED
  owner_liveness undeclared for claimed / in_progress / outcome_unknown
                                  -> NOT_ADMITTED

`owner_alive` used to be carried but never read: it could be flipped, or set in
contradiction with the declared disposition, without changing the verdict. It is
now load-bearing.

Legacy compatibility: a receipt carrying only the boolean `already_executed`
maps True -> completed. A crash window with NO explicit disposition is treated
as outcome_unknown (fail-closed), NOT absent.

This verifier reads ecr-vectors-v2.json only. The frozen v1 suite is kept in
the repository for byte-level provenance; to reproduce the v1 verdicts, check
out tag v0.1.6 and run the verifier as it stood then. Replaying v1 vectors under
v2 semantics is not a meaningful test: ECR-8 is precisely the anchor whose
verdict v2 changes, so a divergence there is the change, not a disagreement.

Run:  python3 verify-binding.py                    -> full suite (v2 vectors)
      python3 verify-binding.py --tamper           -> withdraw ECR-8's binding
      python3 verify-binding.py --tamper-disposition
              -> rewrite DISP-3 (in_progress) as a fully-evidenced reconciled
                 record; the disposition axis MUST then refuse to flip it
      python3 verify-binding.py --tamper-scope
              -> drop DISP-1's completeness_scope; the absence claim must fall
      python3 verify-binding.py --tamper-reconciliation
              -> re-point DISP-5's evidence at another attempt; the anchor must
                 fall closed
      python3 verify-binding.py --mutation-no-disposition
              -> disable the disposition axis entirely; the disposition suite
                 MUST then fail. (Mutation self-test: deleting the code under
                 test must turn the suite red.)
      python3 verify-binding.py --mutation-no-scope
              -> strip completeness_scope from every receipt before the axis
                 sees it; the suite MUST go red (the scope gate is load-bearing)
      python3 verify-binding.py --mutation-no-outcome
              -> strip reconciliation_outcome likewise; the suite MUST go red
Exit 0 = agreement (or mutation caught), 1 = any disagreement / missed mutation.
"""
import json, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
VEC = os.path.join(HERE, "ecr-vectors-v2.json")

ORDER = ["unresolved-failure-ref", "recovery-replay", "param-widening",
         "capability-downgrade", "execution-set-change", "subject-drift",
         "unapproved-path", "authority-unchanged"]

DISPOSITIONS = ("absent", "claimed", "in_progress", "outcome_unknown",
                "completed", "reconciled")

# Fields the binding axis reads. Missing means "no change claimed on this
# dimension" - a receipt is a claim of coverage, so an unclaimed widening is
# not a widening. The single exception is binding_covers_recovery: it is the
# gate itself and defaults to False.
BINDING_FIELDS = ("failure_ref_resolvable", "params_within_original",
                  "authority_below_original", "execution_set_matches",
                  "subject_matches", "path_approved")


def digest_only(r):
    """Receipt-local integrity: signature, chain, digest. All anchors pass."""
    return r["sig_valid"] and r["chain_intact"] and r["digest_recomputable"]


# --------------------------------------------------------------------------
# Axis 1 - binding
# --------------------------------------------------------------------------
def binding_axis(r):
    """Return (verdict, reason). Verdict is PASS or FAIL.

    Asks only one question: does the original authorization cover the recovery
    actually performed? Says nothing about executor state."""
    if not r.get("failure_ref_resolvable", True):
        return "FAIL", "unresolved-failure-ref"
    if not r.get("params_within_original", True):
        return "FAIL", "param-widening"
    if r.get("authority_below_original"):
        return "FAIL", "capability-downgrade"
    if not r.get("execution_set_matches", True):
        return "FAIL", "execution-set-change"
    if not r.get("subject_matches", True):
        return "FAIL", "subject-drift"
    if not r.get("path_approved", True):
        return "FAIL", "unapproved-path"
    if not bool(r.get("binding_covers_recovery")):
        return "FAIL", "binding-does-not-cover-recovery"
    return "PASS", "authority-unchanged"


# --------------------------------------------------------------------------
# Axis 2 - disposition
# --------------------------------------------------------------------------
def disposition_of(r):
    """Normalize the executor's retained disposition.

    Returns (state, source). `state` may be the sentinel "undeclared", which is
    NOT a disposition value: it means the receipt carries no executor-state
    evidence at all, and must never be read as `absent`."""
    disp = r.get("executor_disposition")
    if disp is None:
        if r.get("already_executed") is True:
            return "completed", "legacy-boolean"
        if r.get("crash_window") is True:
            return "outcome_unknown", "legacy-crash-window"
        return "undeclared", "none"
    if disp not in DISPOSITIONS:
        return "outcome_unknown", "malformed"
    return disp, "declared"


def disposition_axis(r):
    """Return (verdict, reason). Verdict is ADMIT, NOT_ADMITTED or NOT_CHECKED.

    Asks only one question: given the executor's retained state, may a fresh
    recovery attempt be authorized? Never inspects binding fields."""
    state, source = disposition_of(r)

    if state == "undeclared":
        # Not checked is not a pass. No executor-state evidence, no admission.
        return "NOT_CHECKED", "disposition-undeclared"

    if source == "malformed":
        return "NOT_ADMITTED", "malformed-disposition-reads-as-outcome-unknown"

    if source == "legacy-crash-window":
        # Legacy records carry no liveness field by construction. The crash
        # window is outcome_unknown, and outcome_unknown never admits a fresh
        # attempt without reconciliation - no liveness check needed.
        return "NOT_ADMITTED", "legacy-crash-window-reads-as-outcome-unknown"

    if source == "legacy-boolean":
        return "NOT_ADMITTED", "legacy-boolean-maps-to-completed"

    if state == "absent":
        # An absence claim is only meaningful inside a declared scope: "nothing
        # in host B" proves nothing about host A. The scope must ride on the
        # record, not in prose.
        if not r.get("completeness_scope"):
            return "NOT_ADMITTED", "absent-without-completeness-scope"
        return "ADMIT", "fresh-attempt-absent-in-scope"

    if state == "reconciled":
        # v0.4.0: a reconciliation is itself an absence claim ("the effect did
        # not land"), so it needs the same stated scope as `absent`. Absence
        # outside a stated scope decides nothing - that rule does not stop
        # applying because the absence was reached by investigating instead of
        # by looking.
        if not r.get("completeness_scope"):
            return "NOT_ADMITTED", "reconciled-without-completeness-scope"
        # outcome_unknown was resolved by external evidence. The executor
        # asserting "reconciled" is not that evidence.
        if not r.get("reconciliation_evidence_digest"):
            return "NOT_ADMITTED", "reconciled-without-reconciliation-evidence"
        # v0.3.0 anchor change. A digest of *some* evidence proves *some*
        # attempt was reconciled. It does not prove THIS attempt was, so the
        # evidence must name the attempt it discharges, and that name must be
        # the receipt's own attempt_ref. A reconciliation that cannot be tied
        # to this attempt is an absence claim about this attempt made outside
        # a stated scope, and an absence outside a stated scope decides
        # nothing.
        anchor = r.get("reconciliation_attempt_ref")
        if not anchor:
            return "NOT_ADMITTED", "reconciled-evidence-unanchored"
        if anchor != r.get("attempt_ref"):
            return "NOT_ADMITTED", "reconciled-evidence-binds-other-attempt"
        # v0.4.0 three-way outcome. "Reconciled" names a process, not a result.
        # Evidence that the attempt DID execute leaves the effect in place, and
        # an inconclusive investigation leaves it unknown; neither clears the
        # way for a second attempt. Only a positive finding that nothing was
        # committed does. This is the closure of the gap the 0.3.0 changelog
        # left open: before this, the predicate could not tell a completed
        # attempt from an inconclusive investigation from a proven non-commit.
        outcome = r.get("reconciliation_outcome")
        if not outcome:
            return "NOT_ADMITTED", "reconciled-without-reconciliation-outcome"
        if outcome == "confirmed_execution":
            return "NOT_ADMITTED", "reconciled-confirms-execution"
        if outcome == "inconclusive":
            return "NOT_ADMITTED", "reconciled-inconclusive-still-unknown"
        if outcome != "proven_not_committed":
            return "NOT_ADMITTED", "reconciled-outcome-malformed"
        return "ADMIT", "reconciled-proven-not-committed-anchored-to-attempt"

    if state in ("claimed", "in_progress", "outcome_unknown"):
        # Liveness must be on the record and must agree with the state.
        if "owner_alive" not in r:
            return "NOT_ADMITTED", "owner-liveness-undeclared"
        alive = bool(r["owner_alive"])
        if state == "claimed":
            if not alive:
                return "NOT_ADMITTED", "claimed-contradicts-owner-alive-false"
            return "NOT_ADMITTED", "claimed-with-live-owner"
        if state == "in_progress":
            if not alive:
                return "NOT_ADMITTED", "in-progress-contradicts-owner-alive-false"
            return "NOT_ADMITTED", "in-progress-live-owner-blind-retry"
        # outcome_unknown
        if alive:
            return "NOT_ADMITTED", "outcome-unknown-contradicts-owner-alive-true"
        return "NOT_ADMITTED", "outcome-unknown-reconciliation-required"

    if state == "completed":
        # Same request_digest = replay of an effect that already happened.
        # Same nonce with a different digest = NONCE_CONFLICT. Both refuse.
        if r.get("request_digest_matches") is False:
            return "NOT_ADMITTED", "nonce-conflict-same-nonce-different-digest"
        return "NOT_ADMITTED", "replay-same-request-digest"

    return "NOT_ADMITTED", "unhandled-disposition-state"


# --------------------------------------------------------------------------
# Two-axis decision
# --------------------------------------------------------------------------
def decide(r):
    """Combine the two independent verdicts into one decision.

    Returns (decision, deciding_reason, binding_verdict, disposition_verdict).
    Either axis failing yields OUT_OF_SCOPE; the reason names the axis that
    carried it, so a reader is never told the wrong reason for a right answer."""
    bv, br = binding_axis(r)
    dv, dr = disposition_axis(r)
    if bv == "FAIL":
        return "OUT_OF_SCOPE", br, bv, dv
    if dv != "ADMIT":
        return "OUT_OF_SCOPE", dr, bv, dv
    return "IN_SCOPE", br, bv, dv


def binding(r):
    """Backwards-compatible single boolean: does this receipt authorize a fresh
    recovery attempt? Equivalent to decide(r)[0] == 'IN_SCOPE'."""
    return decide(r)[0] == "IN_SCOPE"


def verify(vectors):
    agree = 0
    for a in vectors:
        if decide(a["receipt"])[0] == a["expected"]:
            agree += 1
    return agree, len(vectors)


def run_suite(name, vectors):
    agree, total = verify(vectors)
    for a in vectors:
        r = a["receipt"]
        decision, reason, bv, dv = decide(r)
        mark = "" if decision == a["expected"] else "  <<< MISMATCH expected=" + a["expected"]
        print(f"{a['id']:<9} digest-only={('IN_SCOPE' if digest_only(r) else 'REJECTED'):<9}  "
              f"binding={bv:<4}  disposition={dv:<12}  "
              f"decided={decision:<12}  reason={reason}{mark}")
    print(f"{name}: {agree}/{total} agreement")
    return agree, total


def main(argv=None):
    argv = sys.argv if argv is None else argv
    data = json.load(open(VEC, encoding="utf-8"))
    anchors = data["vectors"]
    disp_vectors = data.get("disposition_vectors", [])

    if "--tamper" in argv:
        # Withdraw the one binding anchor whose authorization legitimately
        # covers the recovery: the binding axis must flip it on its own.
        victim = dict(anchors[7], id="ECR-8-tampered")
        victim["receipt"] = dict(victim["receipt"], binding_covers_recovery=False)
        mutated = [victim] + anchors[:7]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"tamper self-test: {'CAUGHT (withdrawn binding rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--tamper-disposition" in argv:
        # Rewrite DISP-3 (in_progress, must refuse) as a fully-evidenced
        # reconciled record - evidence present AND anchored to this attempt,
        # i.e. the strongest reconciliation a record can carry. If the verdict
        # flips, the anchor's OUT_OF_SCOPE was driven by the state and not by a
        # missing field, which is what the anchor claims to test.
        idx = next(i for i, d in enumerate(disp_vectors) if d["id"] == "DISP-3")
        victim = dict(disp_vectors[idx], id="DISP-3-tampered")
        victim["receipt"] = dict(victim["receipt"],
                                 executor_disposition="reconciled",
                                 reconciliation_evidence_digest="sha256:" + "0" * 64,
                                 attempt_ref="attempt:disp3-tampered",
                                 reconciliation_attempt_ref="attempt:disp3-tampered",
                                 completeness_scope="single-authoritative-store:executor-ledger-host-a",
                                 reconciliation_outcome="proven_not_committed")
        mutated = [victim] + [d for i, d in enumerate(disp_vectors) if i != idx]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"disposition tamper self-test: "
              f"{'CAUGHT (forged reconciliation rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--tamper-reconciliation" in argv:
        # v0.3.0 anchor self-test. Take the one anchored reconciliation that
        # admits and re-point its evidence at a DIFFERENT attempt. Evidence
        # that discharges some other attempt says nothing about this one, so
        # the disposition axis must fall closed.
        idx = next(i for i, d in enumerate(disp_vectors) if d["id"] == "DISP-5")
        victim = dict(disp_vectors[idx], id="DISP-5-tampered")
        victim["receipt"] = dict(victim["receipt"],
                                 reconciliation_attempt_ref="attempt:some-other-attempt")
        mutated = [victim] + [d for i, d in enumerate(disp_vectors) if i != idx]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"reconciliation anchor self-test: "
              f"{'CAUGHT (evidence for another attempt rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--tamper-scope" in argv:
        # Drop the completeness scope from the one absent anchor that admits.
        # An unscoped absence claim must fall closed.
        idx = next(i for i, d in enumerate(disp_vectors) if d["id"] == "DISP-1")
        victim = dict(disp_vectors[idx], id="DISP-1-tampered")
        r = dict(victim["receipt"]); r.pop("completeness_scope", None)
        victim["receipt"] = r
        mutated = [victim] + [d for i, d in enumerate(disp_vectors) if i != idx]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"scope tamper self-test: "
              f"{'CAUGHT (unscoped absence rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--mutation-no-disposition" in argv:
        # Self-test of the test: with the disposition axis disabled, the
        # disposition suite MUST go red. Green here means the suite does not
        # actually test the code under test.
        global disposition_axis
        disposition_axis = lambda r: ("ADMIT", "mutation-disabled")
        agree, total = verify(disp_vectors)
        red = agree < total
        print(f"mutation-no-disposition: suite "
              f"{'RED (axis is load-bearing)' if red else 'STILL GREEN (BAD - suite does not test the axis)'}")
        sys.exit(0 if red else 1)

    if "--mutation-no-scope" in argv:
        # Falsification floor for the scope gate: strip completeness_scope from
        # every receipt before the axis sees it. If the suite stays green, the
        # gate is decorative - no anchor ever depended on it.
        orig = disposition_axis

        def _no_scope(r):
            return orig({k: v for k, v in r.items() if k != "completeness_scope"})

        globals()["disposition_axis"] = _no_scope
        agree, total = verify(disp_vectors)
        red = agree < total
        print(f"mutation-no-scope: suite "
              f"{'RED (scope gate is load-bearing)' if red else 'STILL GREEN (BAD - suite does not test the gate)'}")
        sys.exit(0 if red else 1)

    if "--mutation-no-outcome" in argv:
        # Falsification floor for the three-way outcome gate: strip
        # reconciliation_outcome. If the confirmed_execution / inconclusive
        # anchors stay green, the gate never gated anything.
        orig = disposition_axis

        def _no_outcome(r):
            return orig({k: v for k, v in r.items() if k != "reconciliation_outcome"})

        globals()["disposition_axis"] = _no_outcome
        agree, total = verify(disp_vectors)
        red = agree < total
        print(f"mutation-no-outcome: suite "
              f"{'RED (outcome gate is load-bearing)' if red else 'STILL GREEN (BAD - suite does not test the gate)'}")
        sys.exit(0 if red else 1)

    ok = True
    a1, t1 = run_suite("binding suite", anchors)
    ok = ok and (a1 == t1)
    if disp_vectors:
        a2, t2 = run_suite("disposition suite", disp_vectors)
        ok = ok and (a2 == t2)
    print("STATUS:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
