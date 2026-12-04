# 回信 Andrii — Linux 独立复现（2026-12-04）

**状态**：草稿，等主人批后发。
**对应**：Andrii 第二封，2026-12-04 18:03。
**口径依据**：本轮回信前实测核实（见文末「核实记录」），**不认领不属于我方的缺陷**。

---

## 中文摘要（给主人看，不发出）

四件事定调：

1. **三个 pin 的闭合全接受**，直接引用。特别是 `a1372caf` 的 after-effect control——他自己确认早期「claim before handler」批评不再适用，这句可以原文引。
2. **provenance 那条不认领**。查证：`UPSTREAM_PINS` 在我方公开仓库工作树和**完整 git 历史**（7 个分支，`git log --all -S`）里都不存在；我方两个 verifier 都不接受路径参数、不生成 receipt、不把 hash/commit 写进产物；`5604dad`/`1bfd668`/`a1372caf` 不在我方任何分支。所以那个 CLI 不是我方发布的那个，需要他给出 repo + commit。**但设计规则「expected 与 observed 永不同字段」照收**——不管产物是谁的，这个形态是真的，而且正好是我方 ECR 命题的镜像。
3. **unestablished 那条认**。我方 FIELD-MAPPING 本来就记着这个 Known open issue（非空时两轴分报、未并入裁决）。他问的「当前不确定性 vs 要消除的历史不确定性」指出的是更根本的 predicate 缺陷，这个责任在我方——是我们先提 `unestablished` 不可省略的。给完整设计答案，**不承诺时间**。

**四、Brennan 要的 pin 已经存在**

他点名要「把 fail-closed 落进 verify-binding，发新 pin，他重跑第二读」。这件事 v0.2.0 就是——ECR-8 / DISP-1 / DISP-5 三处已落进实现，DISP-10..13 是让检查 load-bearing 的 negative anchor，binding 8/8 + disposition 13/13。pin 是 tag `v0.2.0`，本地已 commit，待 push。

但他五条结论里 **#3（reconciled 不是结果）和 #4（unestablished 是时点不确定性）是真缺口**，而且和 Andrii 第 2 条是同一个缺陷——两人从不同方向收敛到「当前 predicate 分不清已确认执行 / 调查无结论 / 证明未提交」。所以回信里把界线划清了：这个 pin 只承诺关三处，两条深的归 v0.3.0，不让他按错误范围去读。

对照表见同目录 `FIVE-CONCLUSIONS-GAP-ANALYSIS.md`。

另外：Brennan 五字段行 = C-009 属性，回信在办；Radik 三台 Mac 引用附界接受。

---

## 英文正文（待发）

**Subject**: Re: Linux reproduction — three pins closed, two items triaged

Andrii, Brennan,

Thank you for running all three pins on your own machine. Independent reproduction is worth more than a code read, and the after-effect control result is the one I most wanted confirmed.

### What we accept as closed

- `1bfd668` — `retry_safe` is now derived from the signed status in both JSON and MB1, and the previously-accepted `EXECUTED_ONCE + retry_safe=true` receipt is now refused. 28 tests.
- `a1372caf` — the process records and fsyncs the mock effect, then exits before the receipt lands. After restart the effect count is still 1, the new handler is not invoked, and the receipt stays `OUTCOME_UNKNOWN` / `retry_safe=false`. Your reading is right: this is a valid after-effect control, and the earlier "claim before handler" objection no longer applies.
- `5604dad` — regenerated from `edae114`, receipt reproduces byte-for-byte (`eca8a3a6…4515f`), 14/17 and the ECR-8 / DISP-1 / DISP-5 divergences all reproduce. That you called our `binding()` directly and got IN_SCOPE on those three is the confirmation we needed on our own code.

### Item 1 — input provenance: I have to push back on ownership, not on the defect

Before answering I checked our side rather than assuming. Three findings:

1. `UPSTREAM_PINS` does not appear anywhere in our public repository — not in the working tree, and not in the full history (`git log --all -S"UPSTREAM_PINS"` returns nothing across all seven branches).
2. Neither of our verifiers accepts a path argument. `recovery_admission/verify_recovery.py` hardcodes its vector path and takes only `--tamper`; `ecr/verify-binding.py` does the same. Neither one *generates* a receipt — both read a fixed corpus and print PASS/FAIL. Nothing in either writes a pinned upstream hash or a commit id into an artifact.
3. `5604dad`, `1bfd668`, `a1372caf` are not on any branch we publish. We could not resolve them at all.

So the CLI you ran is not the one we publish, and I can't claim the defect as ours without knowing which artifact it is. Could you send the repo URL and commit for the runner you used, plus the exact invocation? If it is a harness you built to drive AER-1 against our corpus, then `UPSTREAM_PINS` is your constant and the binding gap is in that harness — worth fixing, and I would rather fix it with you than have either of us own it by guess.

What I will take from it regardless is the rule: **expected and observed must never share a field.** Whether the artifact is yours or ours, a receipt that reports what the tool believed it read, rather than a digest of the bytes it actually read, is not evidence. We have no receipt-generation path today, so there is nothing for us to patch — but if we ever ship one, that rule goes in first, and I am recording it as a design constraint now.

### Item 2 — `unestablished`: you are right, and it is our gap

This one lands. Our own mapping document already carries it as a known open issue: when `unestablished` is non-empty, v2 reports the two axes separately but does not fold it into the verdict as a third axis. A reader can see which axis decided the result; they cannot see why the disposition axis went unchecked.

Your question sharpens it further. "Is this list current uncertainty, or historical uncertainty that this reconciliation had to resolve?" The current predicate cannot tell three states apart: confirmed executed, investigated with no conclusion, and proven not committed. That is a specification defect, and it is on us — we raised `unestablished` as non-omissible in the first place.

Our answer:

- **Split the field.** `unestablished_inputs` is historical — what the reconciliation was required to resolve. `unresolved` is current — what is still unknown after it. Resolution is per item, not wholesale: a reconciliation releases only the entries its evidence reaches, and whatever it does not reach stays in `unresolved` and keeps blocking. Resolved entries move to the historical list; they do not sit in the admission gate.
- **Admission requires `unresolved` to be empty.** `unestablished_inputs` being non-empty does not block on its own; it records what was owed, it is not a standing hole.
- **`reconciliation_outcome` must name one of three states, with scope**: confirmed execution / inconclusive investigation / proof of non-commitment. `proven_not_committed` is only meaningful with the scope over which non-commitment was established — a single store, a bounded window.
- **`reconciled` on its own releases nothing.** It resolves an input; it does not assert an outcome.

We have not changed code for this. It is a specification decision, and we would rather settle the semantics with you before we touch a predicate.

### To Brennan — the pin

You asked us to land the fail-closed readings in `verify-binding` and send the new pin so you can re-run the second read against it. That is done, and it is what `v0.2.0` is.

The three gaps your second read found are closed in the implementation, not just in prose:

- `ECR-8` — a receipt with no disposition field was defaulted to `absent` and admitted. It is now `NOT_CHECKED` / `disposition-undeclared`. Undeclared is not a pass.
- `DISP-1` — `absent` without `completeness_scope` was admitted. An absence claim is now single-authoritative-store scoped and must say so on the record.
- `DISP-5` — `reconciled` was admitted on the executor's own say-so. It now requires an external `reconciliation_evidence_digest`.

`DISP-10` through `DISP-13` are the negative anchors that make these checks load-bearing — delete any one of them and the suite goes red. Current state: binding 8/8, disposition 13/13.

The pin is tag `v0.2.0`. It is committed locally and not yet pushed. I will send the commit id and tag URL as soon as it is up — do not run against a guess of it.

**What is not in this pin.** Your five conclusions sit a level deeper than the three gaps, and I want the boundary clear before you re-read:

- Your **#2** (absence only within a declared scope) is implemented. What remains is that the scope itself is not yet required to be backed by a published chain commitment.
- Your **#5** (expected vs observed) has no target on our side — we have no receipt-generation path at all; both verifiers read a fixed corpus and emit PASS/FAIL. I have taken it as a design constraint for any generator we ever ship.
- Your **#3** (reconciled is not an outcome) and **#4** (`unestablished` is point-in-time) are **real gaps in our implementation**, and they are the same defect Andrii raised from the other side. Your three-state naming and his split-field proposal converge on one root: the current predicate cannot tell confirmed execution from inconclusive investigation from proof of non-commitment. That is v0.3.0, not this pin.

So: re-read `v0.2.0` against the three gaps it claims to close. If it closes them, say so. If it does not, that is the finding I need. I am not asking you to grade the two deeper items yet — I would rather settle the semantics with you than have you audit a predicate we are about to replace.

### Also

- **Brennan's five-field row** — receipt ID separate from operation K, current authorization reported on its own, and completed/unknown not becoming executable because of a new authorization. Those are the properties of our C-009 thread. That reply is in progress.
- **Radik's three-Mac record** — agreed, and we will cite it as application evidence, not as fault-injection recovery. The distinction goes into the citation.

The attempt_history mapping is at `ecr/FIELD-MAPPING-ATTEMPT-HISTORY.md`, corpus revision `v0.2.0`. It is scoped to the five slots we can both point at; where a slot has no runnable anchor it is marked `proposed`, not evidence. AIUC owns the field naming — this is a mapping onto our semantics, not a claim about AER-1's schema.

Guigui Wang | Correctover

---

## 核实记录（本轮回信前实测，不外发）

| 断言 | 核实方式 | 结果 |
|---|---|---|
| `UPSTREAM_PINS` 不在我方仓库 | `grep -rl`（.py/.mjs/.js/.json）+ `git log --all -S"UPSTREAM_PINS"` | 均为空 |
| 我方无 `--ra-dir` CLI | 完整读 `recovery_admission/verify_recovery.py`（126 行）+ `__main__.py`（4 行） | 只有 `--tamper` |
| 我方 verifier 不生成 receipt | 同上 + grep `ecr/verify-binding.py` | 均只读固定路径输出 PASS/FAIL |
| 我方产物不含 hash/commit | `recovery_admission/recovery-admission-report.json` 结构遍历 | 仅统计，零 hash |
| 三个 commit 不在我方分支 | `git cat-file -t` + `git fetch --all` + `git branch -a`（7 分支） | 前三个 NOT FOUND，仅 `edae114` 存在 |
| 其他仓库有无该 CLI | `gh api` 遍历 ccs-conformance-vectors / mcp-session-audit / verifier-divergence-corpus 文件树 | 无匹配 |
| `unestablished` 在我方代码中 | `grep -rn "unestablished" ecr/` | 仅在文档中，v2 vectors 无此字段 |

**方法论注**：`gh search code` 对本仓库返回空（含对照组 `binding_covers_recovery` 也空），说明该接口不可用，**空结果不作为证据**。上述结论全部由 `git log -S` 和直接读代码得出。

## 一处需要主人确认的口径

回信说「the CLI you ran is not the one we publish」——留了余地（若存在我方私下发出的 artifact，这句仍成立）。如果主人记得确实给 Andrii 发过带 `--ra-dir` 的 harness，需要改这段；否则按现文发出。
