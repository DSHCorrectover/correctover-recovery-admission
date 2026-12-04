# ECR × `attempt_history` — Field Mapping

**Status:** v1.0, 2026-12-04. Reference document, not a specification.
**Scope:** how an AER-1-style evidence record carries every field our recovery-admission
profile needs in order to be checkable by a third party.
**Commitment:** this is deliverable (a) offered on the agent2agent list on 2026-12-01.

---

## 0. What this document is, and what it is not

This is the field-level mapping between three things that were previously only described
in prose:

- the **semantic slots** both sides agreed are required (agent2agent thread,
  2026-11-30 → 2026-12-04: Andrii Akhtanin, Justin Kintzele, Brennan Zambo, Guigui Wang),
- the **ECR receipt fields** this repository actually implements and tests,
- the **`attempt_history` fields** we propose an AER-1 record carry.

It is **not** a claim that AER-1's normative field names are settled. AIUC owns that
naming. What is stable here is the **semantic slot**: if AER-1 lands on different field
names, the mapping renames the left column and nothing else moves. That is deliberate —
a mapping whose validity depends on a name surviving review is not a mapping, it is a
coincidence.

Every row states whether it is **implemented** (backed by an anchor you can run) or
**proposed** (no anchor yet). Rows marked proposed are not evidence. We would rather
publish a short table that is true than a long one that is aspirational.

---

## 1. The five slots

These are the five things a reader of a recovery record must be able to establish. They
are not ours — they came out of the thread, and each is attributed below.

| # | Slot | Question it answers | Origin |
|---|---|---|---|
| 1 | **Logical-operation identity** | is this the same operation as the one already authorized, or a different one reusing a name? | B. Zambo, 2026-12-02 (receipt ID and operation K are separate) |
| 2 | **Authoritative record set** | which store's answer is the one that counts? | Brennan Zambo, 2026-12-02 |
| 3 | **Completeness scope** | over what domain does "there is no record" actually prove something? | Brennan Zambo, 2026-12-02 |
| 4 | **Retained disposition** | what did the executor actually retain about the previous attempt? | Brennan Zambo, 2026-12-02 (refutation of the boolean model) |
| 5 | **Verifier position** | is this judgment made at admission time, or offline after the fact? | Brennan Zambo, 2026-12-02 |

---

## 2. Field mapping

Legend for **Anchor**: `ECR-n` / `DISP-n` = covered by a runnable anchor in
`ecr/ecr-vectors-v2.json`; `—` = proposed, no anchor, not evidence.

### Slot 1 — Logical-operation identity

| | |
|---|---|
| **ECR receipt fields** | `nonce_digest`, `request_digest`, `request_digest_matches` |
| **`attempt_history` fields** | `op_id`, `op_nonce_digest`, `op_request_digest` |
| **Filled by** | the authorizing boundary, **before first dispatch**; the executor binds it and never re-derives it on retry |
| **Anchor** | `DISP-6` (replay), `DISP-7` (nonce conflict) |

`nonce_digest = SHA256(nonce)` is the logical-operation key. `request_digest =
SHA256(canonical{caller, action, params, nonce})` is what was actually asked for.

The separation exists because a params-only digest collides on legitimate work. The
collision was demonstrated against our own corpus during the thread: two legitimate
purchases — same amount, same payee — carried the same `args_digest`, and the record
could not tell them apart. The collision is real and is the reason this slot is split
rather than merged.

**Fail-closed rule:** same `nonce_digest` with a different `request_digest` is
`NONCE_CONFLICT`, refused. Never resolved by picking one.

### Slot 2 — Authoritative record set

| | |
|---|---|
| **ECR receipt fields** | `authority_domain` |
| **`attempt_history` fields** | `record_authority`, `record_set_id` |
| **Filled by** | the executor's authoritative store |
| **Anchor** | — proposed |

One store is authoritative per claim. A record from a non-authoritative store is not
weaker evidence, it is a different claim.

**Fail-closed rule:** no cross-domain absence or double-spend claim. If the record does
not name its authority, it cannot be used to refuse *or* to admit.

### Slot 3 — Completeness scope

| | |
|---|---|
| **ECR receipt fields** | `completeness_scope` |
| **`attempt_history` fields** | `scope`, `scope_query`, `scope_result` |
| **Filled by** | whoever performed the query, at query time |
| **Anchor** | `DISP-1` (scoped absence admits), `DISP-10` (unscoped absence refused) |

"Nothing in host B" proves nothing about host A. The scope must ride on the record and
travel with it — a scope stated in prose does not survive copying, and a record that has
been copied without its scope is not the same record.

**Fail-closed rule:** `absent` without a non-empty `completeness_scope` is refused.
Added in v2 after an independent second read pointed out that we were admitting exactly
that case.

### Slot 4 — Retained disposition

| | |
|---|---|
| **ECR receipt fields** | `executor_disposition`, `owner_alive`, `reconciliation_evidence_digest`, plus legacy `already_executed` / `crash_window` |
| **`attempt_history` fields** | `disposition`, `owner_liveness`, `reconciliation_ref` |
| **Filled by** | the executor's authoritative store, at write time |
| **Anchor** | `DISP-1` … `DISP-13` |

Six states, normative:

| State | Meaning | Admits a fresh attempt? |
|---|---|---|
| `absent` | no retained record, **within a declared scope** | yes |
| `claimed` | `O_CREAT\|O_EXCL` won, handler not finished, owner alive | no |
| `in_progress` | handler running, owner alive — blind retry double-fires | no |
| `outcome_unknown` | owner dead or lease expired; result unknown | no — reconcile first |
| `completed` | result persisted; same digest = replay, different digest = `NONCE_CONFLICT` | no |
| `reconciled` | `outcome_unknown` resolved by **external** evidence | yes |

`owner_liveness` is `{host, boot_id, pid, start_ticks}` — the tuple is what makes the
liveness claim survive PID reuse. `owner_alive` alone is not enough and in v1 it was
carried but never read: it could be flipped, or set in contradiction with the declared
disposition, without changing the verdict. v2 makes it load-bearing (`DISP-13`).

**Fail-closed rules (all four added or tightened in v2):**

- disposition **undeclared** → `NOT_CHECKED`, never `absent` (`DISP-12`). This is the
  point we made ourselves on 2026-12-01 about the non-omissible `unestablished` field,
  applied to our own verifier.
- `reconciled` without `reconciliation_evidence_digest` → refused (`DISP-11`). The
  executor asserting "reconciled" is not external evidence.
- `claimed` / `in_progress` with `owner_alive=false`, or `outcome_unknown` with
  `owner_alive=true` → contradiction, refused (`DISP-13`).
- legacy `already_executed=true` → `completed`; crash window with no explicit
  disposition → `outcome_unknown`, **never** `absent` (`DISP-8`, `DISP-9`).

### Slot 5 — Verifier position

| | |
|---|---|
| **ECR receipt fields** | *(none — this is a property of the verifier, not the record)* |
| **`attempt_history` fields** | `verifier_id`, `verification_mode` (`admission_time` \| `offline`) |
| **Filled by** | the verifier |
| **Anchor** | — proposed |

This slot has no receipt field on purpose. Whether a judgment was made at admission time
or offline is not something the record can assert about itself — it is established by
who ran the check and when, which is why it belongs in `attempt_history` and not in the
receipt.

The distinction matters because the two positions can reach different verdicts on the
same bytes: an offline verifier can see a later reconciliation that an admission-time
verifier could not have seen. A record that does not say which position produced its
verdict cannot be compared with another record.

### Cross-cutting — `unestablished` and `retry_safe`

| | |
|---|---|
| **ECR receipt fields** | *(carried, no anchor)* |
| **`attempt_history` fields** | `unestablished[]`, `retry_safe` |
| **Anchor** | — proposed |

`unestablished` is a non-omissible list of checks that were **not performed**. Missing
checks must never silently read as "all checks passed" — this is the rule we argued for
on 2026-12-01 and it is the rule that, applied to our own verifier, produced the v2
change.

`retry_safe` is the join between slots 4 and 5: it is what an admission-time verifier
consumes, and it is `false` for `claimed` / `in_progress` / `outcome_unknown` /
`completed`. It is derivable from `disposition` and is carried explicitly so that a
consumer who never reads `disposition` still cannot retry unsafely.

**Known open issue 1 — `reconciled` is not an outcome (verdict gap).** The `reconciled`
branch requires a `reconciliation_evidence_digest` to be present, and admits once it is.
Presence is not content. Three kinds of evidence collapse into one admission: evidence of
execution should decide `completed` (replay or NONCE_CONFLICT), evidence of an
inconclusive investigation should leave the operation `outcome_unknown` and still
blocking, and only proof of non-commitment should clear the prior attempt. The current
predicate admits all three. This is the same defect raised independently by Andrii
Akhtanin (from `unestablished` semantics) and Brennan Zambo (from `reconciled` semantics);
they converge on one root — the predicate cannot tell confirmed execution from
inconclusive investigation from proof of non-commitment. Scheduled for v0.3.0:
`reconciliation_outcome` becomes a named three-state field with scope, and bare
`reconciled` stops admitting.

**Known open issue 2 — `unestablished` is not a third axis (reporting gap).** When
`unestablished` is non-empty, v2 reports the two axes separately so a binding failure is
never reported with a disposition reason. It does not yet propagate `unestablished` into
the verdict as a third axis. A reader who sees
`binding=FAIL reason=param-widening disposition=NOT_CHECKED` can tell which axis decided,
but cannot see *why* the disposition axis was not checked. This is a reporting gap, not a
verdict gap, and it is open.

---

## 3. What this table does not cover

- **AER-1's normative field names.** AIUC owns them. This table maps slots, not spellings.
- **The `absent` state for first dispatch.** AER-1 as described verifies a record before
  an effect; on the very first dispatch there is no record yet. The loop — Justin says
  identity is established by the authorizing boundary before dispatch, Brennan says
  identity is established by the record — is not resolved by this mapping. It is a
  boundary question, not a field question.
- **Slots 2 and 5 have no anchors.** They are proposed. A mapping row without an anchor
  is a statement of intent.

---

## 4. Reproduce

```bash
cd ecr
python3 verify-binding.py                     # 8/8 binding + 13/13 disposition
python3 verify-binding.py --tamper            # binding axis is load-bearing
python3 verify-binding.py --tamper-disposition # forged reconciliation is refused
python3 verify-binding.py --tamper-scope      # unscoped absence is refused
python3 verify-binding.py --mutation-no-disposition  # disposition axis is load-bearing
```

Every anchor cited above is in `ecr/ecr-vectors-v2.json` and is replayable without
network access or credentials.

---

## 5. Attribution

The findings that produced the v2 changes are not ours and are recorded as such:

- **J. Kintzele** — the crash-restart disposition gap (slot 4): a receipt can
  survive a restart with the effect applied and no retained record of it; the
  non-omissible `unestablished` argument.
- **B. Zambo** — refutation of the boolean `already_executed` model (slot 4); the
  live-worker gap; `owner_alive` as a carried-but-unchecked field; the separation of
  receipt ID from operation K (slot 1); the observation that an unestablished
  disposition was degrading the reported reason for anchors that failed on the binding
  axis.

Not in this list, deliberately: RA3-0019 (irreversible `ALLOW` sharing the reason
code `clean` with readonly anchors) is a **RA-side** reason-code defect raised by
Xinghua Zhao in her 2026-11-17 review and fixed the same day in F3a. It is not one
of the five slots and it did not produce a v2 change. It is recorded in
`CHANGELOG.md` and `VERIFIED_BY.md`; conflating it with the operation-identity slot
would credit a finding to the wrong person and the wrong axis.

Per `VERIFIED_BY.md`, refutation-class findings are recorded with attribution inside the
case record, not only in a changelog.

---

*Individual submission, not an RFC or an IETF endorsement.*
*Guigui Wang | Correctover*
