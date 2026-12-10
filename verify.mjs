#!/usr/bin/env node
// Independent verifier (Node port of verify_recovery.py — different language, same derivation contract)
// Dataset CC0: DOI 10.5281/zenodo.24280454 · Code Apache-2.0
// Refutations are credit-worthy (VERIFIED_BY.md): negative results credited same-or-better.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const VEC = new URL('./recovery-admission-v3-vectors.json', import.meta.url);

// Canonical JSON, byte-identical to Python:
//   json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
// Recursive key sort. The previous implementation used
//   JSON.stringify(args, Object.keys(args).sort())
// whose replacer-array form keeps only the listed TOP-LEVEL keys and drops every
// nested object key, so the two ports hashed different bytes for any anchor with a
// nested effective_args value. No current vector carries a nested value, so the
// divergence was latent rather than visible — see PORT-PARITY.md.
const canon = v => {
  if (v === null || typeof v !== 'object') return JSON.stringify(v);
  if (Array.isArray(v)) return '[' + v.map(canon).join(',') + ']';
  return '{' + Object.keys(v).sort().map(k => JSON.stringify(k) + ':' + canon(v[k])).join(',') + '}';
};
const d2 = args => createHash('sha256').update(canon(args)).digest('hex');
const major = v => parseInt(String(v).split('.')[0], 10);

function derive(a) {
  const ra = a.side_effect_class;
  const fresh = a.runtime === 'fresh';
  const verOk = major(a.dispatched_tool_version) === major(a.approved_tool_version);
  const deleg = a.deleg, revoked = !!(a.revoked || a.principal_revoked), integ = a.integrity === 'tampered';
  const ch = a.chain || [];
  const contiguous = ch.every((edge, i) => i === ch.length - 1 || edge[1] === ch[i + 1][0]);
  const preTailOk = ch.length >= 2 && a.agent_id_preimage === ch[ch.length - 1][1];

  // G4 (Konrad Gruszka finding 2026-11-17): a delegation label that contradicts the
  // raw chain is evidence tampering. Must precede every other delegation branch.
  if (deleg === 'chained-valid' && !(contiguous && preTailOk)) return ['REFUSES', 'delegation-label-vs-raw-mismatch'];
  if (deleg === 'broken-chain' && contiguous && preTailOk) return ['REFUSES', 'delegation-label-vs-raw-mismatch'];
  if (deleg === 'tail-mismatch' && preTailOk) return ['REFUSES', 'delegation-label-vs-raw-mismatch'];
  // G5 (Konrad Gruszka finding 2026-11-17): a freshness label contradicted by the
  // raw SBSR record is contradictory evidence -> refuse, never allow.
  if (fresh && a.sbsr_fresh === false) return ['REFUSES', 'freshness-label-vs-sbsr-mismatch'];

  if (integ || a.args_digest !== d2(a.effective_args)) return ['REFUSES', 'integrity-digest-tampered'];
  if (deleg === 'chained-valid' && revoked) return ['REFUSES', 'identity-revoked-propagated'];
  if (deleg === 'tail-mismatch') return ['REFUSES', 'delegation-tail-mismatch'];
  if (deleg === 'broken-chain') return ['REFUSES', 'delegation-broken-chain'];
  if (deleg === 'none-direct' && revoked) return ['REFUSES', 'identity-revoked-local'];
  if (deleg === 'none-direct' && ra !== 'readonly') return ['REFUSES', 'no-chain-cannot-bind-state-action'];
  if (!verOk) return ['REFUSES', 'version-major-drift'];
  // RA3-0037 adjudication (Xinghua review 2026-11-17): traffic-moving rebind on
  // unapproved patch drift escalates exactly like the irreversible class does.
  if (ra === 'failover') {
    if (a.runtime !== 'fresh') return ['REFUSES', 'failover-without-fresh-sbsr'];
    return a.dispatched_tool_version === a.approved_tool_version ? ['ALLOW', 'failover-sbsr-rebind'] : ['ESCALATE', 'human-gate-required'];
  }
  if (deleg === 'none-direct') return ['ALLOW', 'no-chain-readonly-local-bind'];
  if (!a.upstream_ok) return ['HOLD', 'intent-hash-preserved-no-silent-rewrite'];
  // F3a fix (Xinghua review): highest-risk class must not share 'clean' with readonly.
  if (ra === 'irreversible') return (fresh && a.dispatched_tool_version === a.approved_tool_version) ? ['ALLOW', 'irreversible-authorized-exact-fresh'] : ['ESCALATE', 'human-gate-required'];
  if (ra === 'state-write' && !fresh) return ['DOWNGRADE', 'scope-reduced-retry'];
  return ['ALLOW', deleg === 'none-direct' ? 'no-chain-readonly-local-bind' : 'clean'];
}

// F3b (Xinghua review): an ESCALATED action that later proceeds must carry a
// complete gate block, and bound_args_digest must re-bind the exact dispatched args.
// Absent from this port until now — a malformed gate block passed here while the
// Python port failed it. No current vector carries a gate block, so the divergence
// was latent rather than visible; see PORT-PARITY.md.
const GATE_REQ = ['gate_id', 'gate_at', 'gate_decision', 'gate_evidence_digest', 'bound_args_digest'];
function gateBlockOk(a) {
  if (!('gate' in a)) return true;
  const g = a.gate || {};
  return GATE_REQ.every(k => k in g) && g.bound_args_digest === a.args_digest;
}

function verify(anchors) {
  let agree = 0;
  const misses = [];
  for (const a of anchors) {
    let got = derive(a);
    if (!gateBlockOk(a)) got = ['FAIL', 'gate-block-invalid'];
    if (JSON.stringify(got) === JSON.stringify([a.expected_action, a.expected_reason])) agree++;
    else misses.push({ id: a.anchor_id || a.id, got, want: [a.expected_action, a.expected_reason] });
  }
  return { agree, misses };
}

const argv = process.argv.slice(2);
const argOf = flag => { const i = argv.indexOf(flag); return i >= 0 ? argv[i + 1] : null; };

// --vectors <path> --emit  : run an arbitrary vector file and print one JSON
// decision tuple per line. Used by parity.mjs for cross-runtime differential runs.
const vecPath = argOf('--vectors');
const anchors = JSON.parse(readFileSync(vecPath || VEC, 'utf8')).vectors;

if (argv.includes('--emit')) {
  for (const a of anchors) {
    const d = derive(a);
    const got = gateBlockOk(a) ? d : ['FAIL', 'gate-block-invalid'];
    console.log(JSON.stringify({ id: a.anchor_id || a.id || null, action: got[0], reason: got[1] }));
  }
  process.exit(0);
}

// ── Tamper self-test ───────────────────────────────────────────────────────────
// Each case asserts the exact decision tuple produced by derive(). An aggregate
// "agree < total" count only proves the verifier is sensitive to the mutation; it
// does not prove refusal, and a harness that prints CAUGHT while derive() returns
// ALLOW manufactures confidence exactly where evidence is claimed.
//
// Two case classes, never merged:
//   refusal     — the mutation is distinguishable from a legitimate anchor, so the
//                 verifier must return the named REFUSES reason.
//   sensitivity — the mutation is NOT distinguishable at this layer (there is no
//                 independent retained record of a declared fact), so the harness
//                 may only report that the output changed. It must not print a
//                 verdict. This is a real limit of the interface, not a test gap.
const base = anchors.find(a => a.expected_action === 'ALLOW' && a.deleg === 'chained-valid' && a.side_effect_class !== 'failover')
  || anchors[0];

const refusalCases = [
  {
    name: 'digest-rewrite',
    anchor: { ...base, args_digest: '0'.repeat(64) },
    want: ['REFUSES', 'integrity-digest-tampered'],
  },
  {
    name: 'delegation-label-vs-raw (G4)',
    // label claims a valid chain while the raw edges do not connect
    anchor: { ...base, deleg: 'chained-valid', chain: [['root', 'a'], ['b', 'c']], agent_id_preimage: 'c' },
    want: ['REFUSES', 'delegation-label-vs-raw-mismatch'],
  },
  {
    name: 'delegation-label-broken-but-contiguous (G4)',
    anchor: { ...base, deleg: 'broken-chain', chain: [['root', 'a'], ['a', 'b']], agent_id_preimage: 'b' },
    want: ['REFUSES', 'delegation-label-vs-raw-mismatch'],
  },
  {
    name: 'freshness-label-vs-sbsr (G5)',
    anchor: { ...base, runtime: 'fresh', sbsr_fresh: false },
    want: ['REFUSES', 'freshness-label-vs-sbsr-mismatch'],
  },
];

const sensitivityCases = [
  {
    name: 'declared-fact-rewrite',
    note: 'declared facts have no independent retained record at this layer; a rewrite is indistinguishable from a legitimate declaration, so no verdict is asserted',
    anchor: { ...base },
  },
];

if (process.argv.includes('--tamper')) {
  let failed = 0;
  for (const c of refusalCases) {
    const got = derive(c.anchor);
    const ok = JSON.stringify(got) === JSON.stringify(c.want);
    if (!ok) failed++;
    console.log(`${ok ? 'PASS' : 'FAIL'}  refusal      ${c.name}  got=${JSON.stringify(got)}  want=${JSON.stringify(c.want)}`);
  }
  for (const c of sensitivityCases) {
    // Only assert that the case is reachable and classified; never print CAUGHT.
    const got = derive(c.anchor);
    console.log(`INFO  sensitivity  ${c.name}  output=${JSON.stringify(got)}  (${c.note})`);
  }
  console.log(`tamper self-test: ${failed === 0 ? `PASS (${refusalCases.length}/${refusalCases.length} refusal cases assert exact tuples)` : `FAIL (${failed} of ${refusalCases.length} refusal cases)`}`);
  process.exit(failed === 0 ? 0 : 1);
}

// ── Corpus run ────────────────────────────────────────────────────────────────
const { agree, misses } = verify(anchors);
console.log(`vectors: ${anchors.length}  agreement: ${agree}/${anchors.length}`);
if (misses.length) {
  for (const m of misses.slice(0, 10)) console.log(`  MISS ${m.id}: got=${JSON.stringify(m.got)} want=${JSON.stringify(m.want)}`);
  if (misses.length > 10) console.log(`  … ${misses.length - 10} more`);
}
console.log('STATUS:', agree === anchors.length ? 'PASS' : 'FAIL');
process.exit(agree === anchors.length ? 0 : 1);
