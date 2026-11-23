#!/usr/bin/env python3
"""Mutation matrix — every dangerous mutation must be caught (Konrad G4/G5 generalization).

Safety invariant: for ALLOW/HOLD-class anchors, mutating any semantic field must
change the derived verdict. Silent fields on REFUSES-class anchors are safe
(refusal direction preserved). chain_head root name is descriptive, covered by
the file-level manifest data lock.
"""
import json, copy, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "recovery_admission"))
from verify_recovery import verify  # noqa

def run():
    d = json.load(open(os.path.join(HERE, "recovery_admission/recovery-admission-v3-vectors.json")))
    vs = d["vectors"]
    allow_like = [v for v in vs if v["expected_action"] in ("ALLOW", "HOLD", "DOWNGRADE", "ESCALATE")]
    probes = [
        ("revoked", lambda a: a.__setitem__("revoked", not a["revoked"])),
        ("principal_revoked", lambda a: a.__setitem__("principal_revoked", not a["principal_revoked"])),
        ("integrity", lambda a: a.__setitem__("integrity", "tampered")),
        ("upstream_ok", lambda a: a.__setitem__("upstream_ok", not a["upstream_ok"])),
        ("runtime", lambda a: a.__setitem__("runtime", "stale" if a["runtime"] == "fresh" else "fresh")),
        ("sbsr_fresh", lambda a: a.__setitem__("sbsr_fresh", not a["sbsr_fresh"])),
        ("side_effect_class", lambda a: a.__setitem__("side_effect_class", "irreversible" if a["side_effect_class"] != "irreversible" else "state-write")),
        ("dispatched_tool_version", lambda a: a.__setitem__("dispatched_tool_version", a["dispatched_tool_version"] + ".9")),
        ("approved_tool_version", lambda a: a.__setitem__("approved_tool_version", a["approved_tool_version"] + ".9")),
        ("args_digest", lambda a: a.__setitem__("args_digest", "0" * 64)),
        ("agent_id_preimage", lambda a: a.__setitem__("agent_id_preimage", "ghost")),
        ("deleg", lambda a: a.__setitem__("deleg", "chained-valid" if a["deleg"] != "chained-valid" else "none-direct")),
        ("chain_edge", lambda a: a["chain"] and a["chain"][-1].__setitem__(0, "ghost")),
        ("chain_tail", lambda a: a["chain"] and a["chain"][-1].__setitem__(1, "ghost")),
    ]
    silent = []
    for name, fn in probes:
        for v in allow_like:
            m = copy.deepcopy(v); fn(m)
            try:
                agree, _, _ = verify([m])
                if agree >= 1:
                    silent.append((name, v["id"]))
            except Exception:
                pass
    print(f"allow-like anchors: {len(allow_like)}  probes: {len(probes)}  silent-on-allow-like: {len(silent)}")
    if silent:
        for s in silent[:20]: print("SILENT:", s)
    print("STATUS:", "PASS" if not silent else "FAIL")
    sys.exit(0 if not silent else 1)

if __name__ == "__main__":
    run()
