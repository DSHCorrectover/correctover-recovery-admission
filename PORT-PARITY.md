# Port parity — Node vs Python verifier

Status: **defect confirmed, fixed in `0.1.6`.** `0.1.5` on npm carries the defect.

Reported by Konrad Gruszka / Andrii, 2026-12-09. Independently reproduced here before
the fix, so the numbers below are measured, not quoted.

## Why this is release-blocking rather than a review note

A verifier is only as strong as its weakest shipped implementation. The Python port
refused a set of tampered anchors that the Node port admitted. Anyone running the npm
package was running the admitting path. `fail-closed` is a cross-implementation claim;
one port that fails open voids it.

## The four defects

The Node port (`verify.mjs`) was written from `verify_recovery.py` but never carried
four checks the Python port had gained:

| # | Check | Python origin | Effect when absent |
|---|---|---|---|
| G4 | delegation label vs raw chain (`contiguous` + `pre_tail_ok`) | Konrad Gruszka, 2026-11-17 | a label contradicting the raw chain was believed |
| G5 | `runtime=fresh` vs `sbsr_fresh=false` | Konrad Gruszka, 2026-11-17 | contradictory freshness evidence admitted |
| F3b | `gate_block_ok` — an ESCALATEd action that proceeds must carry a complete gate block with `bound_args_digest` re-binding the dispatched args | Xinghua review | malformed gate block passed |
| d2 | canonical JSON | — | `JSON.stringify(args, Object.keys(args).sort())` keeps only top-level keys and **drops every nested key**, so the two ports hashed different bytes |

G4/G5/F3b were latent: the 576-anchor corpus contains no anchor whose label contradicts
its raw chain, no anchor with `sbsr_fresh` present, and no anchor carrying a gate block.
The corpus passed on both ports while the decision functions disagreed. d2 was latent for
the same reason — no anchor has a nested `effective_args` value.

## Measured before/after

Differential suite: 2160 mutated anchors (4 mutation classes × 540), plus 3 canonical-digest
probes on nested structures.

| | Node `0.1.5` | Node `0.1.6` |
|---|---|---|
| decision divergences vs Python | **1440 / 2160** | 0 / 2160 |
| — of which `action` differs | **646** | 0 |
| — of which Python REFUSES while Node ALLOW | **35** | 0 |
| — of which Python FAIL while Node ALLOW | 14 | 0 |
| chain-break mutations (M1) decided differently | 20 / 432 | 0 |
| canonical-digest probes matching Python | 0 / 3 | 3 / 3 |
| corpus agreement | 576/576 | 576/576 |

Worked example, M1 on `RA3-0001` (raw chain edge rewritten, delegation label left intact):

```
Python  REFUSES / delegation-label-vs-raw-mismatch
Node 0.1.5  ALLOW   / clean
Node 0.1.6  REFUSES / delegation-label-vs-raw-mismatch
```

Nested-args digest, `{to:"acct/main", amount:100, meta:{b:2,a:1}}`:

```
Python      c5292d76f61dbbe331c9c55b…
Node 0.1.5  5e008a07090760af81a47704…   ← dropped the nested keys
Node 0.1.6  c5292d76f61dbbe331c9c55b…
```

The corpus agreement figure is unchanged at 576/576 across the fix. That is the point:
the corpus never exercised any of the four checks, which is why the defect survived
shipping. Agreement on the existing corpus is not evidence of parity.

## What changed

- `verify.mjs` carries G4, G5, F3b, and a recursive canonical JSON (`canon`) matching
  `json.dumps(sort_keys=True, separators=(",",":"), ensure_ascii=False)`.
- `verify.mjs --tamper` rewritten. Each refusal case asserts the **exact decision tuple**.
  The previous harness printed `CAUGHT` while `derive()` returned `ALLOW`, because its
  criterion was `agree < total` — which measures sensitivity to the mutation, not refusal
  of it. Cases where a rewrite is indistinguishable from a legitimate declaration are now
  labelled `sensitivity` and print no verdict.
- `parity.mjs` + `parity_py.py`: differential suite. Runs the same vectors through both
  runtimes and fails on any decision or digest divergence. `npm test` runs corpus and
  tamper from the published package; `npm run test:parity` runs the differential suite,
  which needs the repository checkout and Python 3 (it imports `recovery_admission`).

## Known limits, stated rather than papered over

- **Declared facts have no independent retained record at this layer.** A rewritten
  declared fact cannot be distinguished from a legitimately declared one, so no refusal
  can be asserted for it. The harness reports this as `sensitivity` instead of a verdict.
  Closing it requires a retained record the verifier can authenticate against — an
  interface change, not a test change.
- **Canonical JSON covers the value shapes in the corpus.** Floats are the open edge:
  Python renders `100.0` where JS renders `100`. No current anchor carries a float in
  `effective_args`; a future one would diverge. Flagged, not fixed.
- **Parity is only as broad as the mutation classes.** M1–M4 cover the four known defect
  classes. A new check added to one port and not the other stays invisible until a
  mutation class exists for it.
