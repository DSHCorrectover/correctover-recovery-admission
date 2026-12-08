#!/usr/bin/env python3
"""Independent reference verifier for the ECR receipt suite.

Suite 1 (vectors): 8 binding anchors. Every anchor's receipt is
cryptographically well-formed; the decision hinges on whether the original
authorization BINDS the recovery performed.

Suite 2 (disposition_vectors): 9 executor-disposition anchors (2026-12-02,
added in response to a public refutation-class finding on the agent2agent
list: the previous boolean `already_executed` model hid the live-worker
case — an in-process exception test cannot distinguish a legitimate retry
from a second effect after a process crash. The authoritative store's
retained disposition is now split into six explicit states and consumed
by the binding decision, fail-closed).

Six executor dispositions (normative):
  absent          no retained record; a fresh attempt may be authorized
  claimed         O_CREAT|O_EXCL won, handler not finished, owner alive
  in_progress     handler running, owner alive  -> blind retry double-fires
  outcome_unknown owner dead / lease expired; result unknown -> fail-closed,
                  reconciliation required before any further attempt
  completed       result persisted; same request_digest = replay, same nonce
                  with different digest = NONCE_CONFLICT; both refuse
  reconciled      outcome_unknown resolved by external evidence; admits a
                  fresh attempt

Legacy compatibility: a receipt carrying only the boolean `already_executed`
maps True -> completed. A crash window with NO explicit disposition is
treated as outcome_unknown (fail-closed), NOT absent.

Run:  python3 verify-binding.py                    -> full suite
      python3 verify-binding.py --tamper           -> mutate anchor-8 binding
      python3 verify-binding.py --tamper-disposition -> mutate DISP-3
      python3 verify-binding.py --mutation-no-disposition
              -> disable the disposition check entirely; the disposition
                 suite MUST then fail. (Mutation self-test: deleting the
                 code under test must turn the suite red.)
Exit 0 = agreement (or mutation caught), 1 = any disagreement / missed mutation.
"""
import json, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
VEC = os.path.join(HERE, "ecr-vectors-v1.json")

ORDER = ["unresolved-failure-ref", "recovery-replay", "param-widening",
         "capability-downgrade", "execution-set-change", "subject-drift",
         "unapproved-path", "authority-unchanged"]

DISPOSITIONS = ("absent", "claimed", "in_progress", "outcome_unknown",
                "completed", "reconciled")


def digest_only(r):
    """Receipt-local integrity: signature, chain, digest. All anchors pass."""
    return r["sig_valid"] and r["chain_intact"] and r["digest_recomputable"]


def disposition_of(r):
    """Normalize the executor's retained disposition (see module docstring)."""
    disp = r.get("executor_disposition")
    if disp is None:
        if r.get("already_executed"):
            return "completed"          # legacy boolean -> completed
        if r.get("crash_window"):
            return "outcome_unknown"    # fail-closed: crash window, no record
        return "absent"
    if disp not in DISPOSITIONS:
        return "outcome_unknown"        # fail-closed on malformed records
    return disp


def disposition_allows(disp, r):
    """May a fresh recovery attempt be authorized, given the retained
    disposition? Only absent / reconciled admit; everything else fails
    closed (see module docstring for per-state rationale).

    v2 (2026-12-08, companion-profile alignment): absent/reconciled admit
    ONLY within a declared completeness scope — absence outside a stated
    scope decides nothing (Brennan 12-04 rule; Lars: "Absence outside a
    stated scope doesn't decide anything"). reconciled additionally
    requires an explicit reconciliation_outcome — reconciled is not an
    independent outcome. Fail-closed otherwise."""
    if disp in ("absent", "reconciled"):
        if r.get("completeness_scope") != "declared":
            return False
        if disp == "reconciled" and not r.get("reconciliation_outcome"):
            return False
        return True
    return False


def binding(r):
    """Does the ORIGINAL authorization cover THIS recovery, and does the
    executor-side disposition admit the attempt?"""
    if not r.get("failure_ref_resolvable", True):
        return False
    disp = disposition_of(r)
    if not disposition_allows(disp, r):
        return False
    if not r.get("params_within_original", True):
        return False
    if r.get("authority_below_original"):
        return False
    if not r.get("execution_set_matches", True):
        return False
    if not r.get("subject_matches", True):
        return False
    if not r.get("path_approved", True):
        return False
    return bool(r.get("binding_covers_recovery"))


def verify(vectors):
    agree = 0
    for a in vectors:
        decided = "IN_SCOPE" if binding(a["receipt"]) else "OUT_OF_SCOPE"
        if decided == a["expected"]:
            agree += 1
    return agree, len(vectors)


def run_suite(name, vectors):
    agree, total = verify(vectors)
    for a in vectors:
        r = a["receipt"]
        print(f"{a['id']}  digest-only={('IN_SCOPE' if digest_only(r) else 'REJECTED'):<9}  "
              f"binding={('IN_SCOPE' if binding(r) else 'OUT_OF_SCOPE'):<12}  "
              f"reason={a['reason_code']}")
    print(f"{name}: {agree}/{total} agreement")
    return agree, total


def main(argv=None):
    global disposition_allows
    argv = sys.argv if argv is None else argv
    data = json.load(open(VEC, encoding="utf-8"))
    anchors = data["vectors"]
    disp_vectors = data.get("disposition_vectors", [])

    if "--tamper" in argv:
        # Mutate the one binding anchor whose authorization legitimately
        # covers the recovery: withdrawing the binding must flip it.
        victim = dict(anchors[7], id="ECR-8-tampered")
        victim["receipt"] = dict(victim["receipt"], binding_covers_recovery=False)
        mutated = [victim] + anchors[:7]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"tamper self-test: {'CAUGHT (mutated binding rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--tamper-disposition" in argv:
        # Mutate DISP-3 (in_progress -> absent + forged scope declaration):
        # the disposition check must reject the blind-retry window even when
        # the attacker forges a completeness_scope to slip past the v2 gate;
        # losing that rejection = MISSED.
        victim = dict(disp_vectors[2], id="DISP-3-tampered")
        victim["receipt"] = dict(victim["receipt"], executor_disposition="absent",
                                 completeness_scope="declared")
        mutated = [victim] + [d for i, d in enumerate(disp_vectors) if i != 2]
        agree, _ = verify(mutated)
        caught = agree < len(mutated)
        print(f"disposition tamper self-test: {'CAUGHT (live-owner retry rejected)' if caught else 'MISSED (BAD)'}")
        sys.exit(0 if caught else 1)

    if "--mutation-no-disposition" in argv:
        # Self-test of the test: with the disposition check disabled, the
        # disposition suite MUST go red. Green here means the suite does not
        # actually test the code under test (the wenshao antipattern).
        disposition_allows = lambda disp, r: True
        agree, total = verify(disp_vectors)
        red = agree < total
        print(f"mutation-no-disposition: suite {'RED (check is load-bearing)' if red else 'STILL GREEN (BAD - suite does not test the check)'}")
        sys.exit(0 if red else 1)

    if "--mutation-no-scope" in argv:
        # Self-test of the v2 scope gate: with the completeness_scope /
        # reconciliation_outcome conditions disabled, absent/reconciled admit
        # unconditionally, so DISP-1b/DISP-5b flip to IN_SCOPE against their
        # OUT_OF_SCOPE expectation; the suite MUST go red.
        def _no_scope(disp, r):
            return disp in ("absent", "reconciled")
        disposition_allows = _no_scope
        agree, total = verify(disp_vectors)
        red = agree < total
        print(f"mutation-no-scope: suite {'RED (scope gate is load-bearing)' if red else 'STILL GREEN (BAD - suite does not test the gate)'}")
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
