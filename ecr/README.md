# ECR — Evidence-Carrying Runtime（执行面）

> the runtime that signs its own recovery.

**品类词汇表（8 reason codes）**: `unresolved-failure-ref` / `recovery-replay` / `param-widening` / `capability-downgrade` / `execution-set-change` / `subject-drift` / `unapproved-path` / `authority-unchanged`

**核心命题（可被任何人跑一遍验证）**: 一条签名正确、哈希链完整、digest 可复算的恢复收据，在 8 个真实场景里有 7 个仍然代表一次未经授权的权限变更。

```bash
python3 verify-binding.py                            # -> 8/8 binding + 19/19 disposition, STATUS: PASS
python3 verify-binding.py --tamper                   # -> CAUGHT (withdrawn binding rejected)
python3 verify-binding.py --tamper-disposition       # -> CAUGHT (forged reconciliation rejected)
python3 verify-binding.py --tamper-scope             # -> CAUGHT (unscoped absence rejected)
python3 verify-binding.py --tamper-reconciliation    # -> CAUGHT (evidence for another attempt rejected)
python3 verify-binding.py --mutation-no-disposition  # -> RED (disposition axis is load-bearing)
python3 verify-binding.py --mutation-no-scope        # -> RED (scope gate is load-bearing)
python3 verify-binding.py --mutation-no-outcome      # -> RED (outcome gate is load-bearing)
```

## 版本导航：reconciled 的三次收紧

外部复算者最容易踩的坑是拿一个旧 tag 去验一条新主张。下面每个 tag 都是一个可 clone 的 commit，行末标注 `reconciled` 当时被约束到什么程度。

| tag | commit | 引入什么 | `reconciled` 当时的状态 |
|---|---|---|---|
| `v0.1.0` | `08cf99c` | v1 单轴 verifier | disposition 短路在 binding 之前；`reconciled` 只要求证据存在 |
| `v0.2.0` | `fcecf75` | 两轴分离；fail-closed 读法反打自家套件 | 同上，但理由不再错位 |
| `v0.3.0` | `5e8fe2e` | 证据必须锚定它解除的那一次尝试 | scope + evidence + anchor 三道门；**无 outcome 门** |
| `v0.4.0` | `c16ffc3` | `reconciled` 是缺席主张，且只有「证明未提交」放行 | scope + evidence + anchor + 三态 outcome 四道门 |

三条容易误读的边界：

**1. `v0.3.0` 没有 outcome 门。** 在 `v0.3.0` 上，`reconciled` + 声明的 `completeness_scope` + 锚定到本次尝试的证据 + `reconciliation_outcome=confirmed_execution`（意思是「首次尝试确实执行了」）会**放行**。放行即再执行一次，也就是双发。这不是修辞。实测：同一条收据（`reconciled` + 声明 scope + 锚定本次尝试的证据 + `reconciliation_outcome=confirmed_execution`）在 `v0.3.0` 上 `decide()` 返回 `('IN_SCOPE', 'authority-unchanged', 'PASS', 'ADMIT')`；在 `v0.4.0` 上返回 `('OUT_OF_SCOPE', 'reconciled-confirms-execution')`。

**2. `59dd2cc` 不是 tag，也不能作为权威锚。** 它是并行分支上的一个中间 commit，`disposition_allows()` 对 `reconciled` 只有两个检查：`completeness_scope` 非空（真实有效）、`reconciliation_outcome` 非空（只查存在性）。同一个攻击收据在它上面同样放行。对外引用一律用 `v0.4.0`。

**3. 冻结层不随版本语义一起走。** `ecr-vectors-v1.json` 在所有 tag 上字节相同（sha256 `6d1e9462...`）。v2 语义只写进 `ecr-vectors-v2.json`。若某个 revision 让 v1 文件的哈希变了，那是 provenance 破损，不是「升级」。

一句话：`a gate that only checks presence is not a gate`。判断一个 tag 能不能用来验 `reconciled`，看它有没有第四道门，不要看它是否「已经有 outcome 字段」。

## 两轴分离（v2，2026-12-04）

v1 把 disposition 检查短路在 binding 检查之前，后果不只是「可能误拒」，更是**理由错位**：ECR-3..7 明明因 `param-widening` / `subject-drift` 被拒，报告却说 disposition 未确立。v2 拆成两个独立计算的轴，各自报裁决：

| 轴 | 问什么 | 取值 |
|---|---|---|
| **binding** | 原授权是否覆盖本次恢复 | `PASS` / `FAIL` |
| **disposition** | 执行器保留状态是否允许新尝试 | `ADMIT` / `NOT_ADMITTED` / `NOT_CHECKED` |

`decide()` 返回 `(decision, deciding_reason, binding_verdict, disposition_verdict)`。任一轴失败即 `OUT_OF_SCOPE`，但 `deciding_reason` 必指明是哪条轴决定的。`NOT_CHECKED` 是独立取值——**未检查不能读成通过**，也不同于「检查了但不放行」。

## v2 修了什么（三处独立缺陷，不是同一形态）

公开二读（B. Zambo）报告 3 处分歧 ECR-8 / DISP-1 / DISP-5，描述为「同一形态：disposition 未确立时判 IN_SCOPE」。逐条读 receipt 后确认是三个不同的缺陷：

| anchor | v1 receipt 实况 | 缺陷 |
|---|---|---|
| `ECR-8` | 只有 4 个 digest 字段，**完全没有 disposition 字段** | fallback 默认成 `absent` → 放行。「未检查当成通过」，正是我方 2026-12-01 自己说过的 `unestablished` 不能静默读成 passed |
| `DISP-1` | 有 `executor_disposition: "absent"`，**无 completeness_scope** | `absent` 是断言，需声明查询范围。Host B 无记录 ≠ Host A 无记录 |
| `DISP-5` | 有 `executor_disposition: "reconciled"`，**无外部证据** | `reconciled` 门槛应高于 `absent`。执行器自称不是外部证据 |

另外确认 `owner_alive` 在 v1 是**死字段**：DISP-2 的 `owner_alive` 从 true 改成 false，裁决不变（`claimed` 本身就 `NOT_ADMITTED`）。携带字段能改、能与 disposition 矛盾却不改裁决 = 未被检查绑定。v2 让它 load-bearing。

## 新增负 anchor（DISP-10..13）

这四条不改变任何已有结论，作用是让新增检查**load-bearing**——删掉检查，套件必红：

| anchor | 场景 | 期望 |
|---|---|---|
| `DISP-10` | `absent` 无 `completeness_scope` | OUT_OF_SCOPE |
| `DISP-11` | `reconciled` 无 `reconciliation_evidence_digest` | OUT_OF_SCOPE |
| `DISP-12` | 完全无 disposition 字段（`undeclared`） | OUT_OF_SCOPE |
| `DISP-13` | `claimed` + `owner_alive=false`（矛盾） | OUT_OF_SCOPE |

## v0.3.0 换锚：对账证据必须绑定它解除的那一次尝试（2026-12-08）

v2 的 `reconciled` 只要求 `reconciliation_evidence_digest` 存在。这是一个**锚定错误**：一个「*某个*证据的摘要」只证明「*某次*尝试被对账了」，不证明「**这一次**被对账了」。执行器可以拿 A 次尝试的对账证据，去给 B 次尝试声明 `reconciled`。这与 `absent` 没有 `completeness_scope` 是同一类缺陷——关于本次尝试的主张，证据却来自本次尝试之外。

v0.3.0 把证据绑到它解除的那次尝试：

| 条件 | 判决 | reason |
|---|---|---|
| `reconciled` 无 `reconciliation_evidence_digest` | NOT_ADMITTED | `reconciled-without-reconciliation-evidence` |
| 有 evidence，无 `reconciliation_attempt_ref` | NOT_ADMITTED | `reconciled-evidence-unanchored` |
| `reconciliation_attempt_ref` ≠ receipt 自己的 `attempt_ref` | NOT_ADMITTED | `reconciled-evidence-binds-other-attempt` |
| 有 evidence 且 `reconciliation_attempt_ref` == `attempt_ref` | ADMIT | `reconciled-proven-not-committed-anchored-to-attempt`（v0.4.0 起；0.3.0 时为 `reconciled-by-external-evidence-anchored-to-attempt`） |

四条锚构成完整的门槛阶梯，每一级有独立 reason code，读者可精确定位拒绝原因：`DISP-11`（无证据）→ `DISP-14`（有证据未锚定）→ `DISP-15`（锚到别的尝试）→ `DISP-5`（锚对，唯一合法 reconciled）。

ADMIT 的 reason 字符串本身把「已锚定」写进判决输出，读者不必去猜是哪一级放行的。

自测：`--tamper-reconciliation` 把 `DISP-5` 的证据改指向别的 attempt，disposition 轴必须 fall closed——CAUGHT 即证明这条新门槛 load-bearing 而非装饰。`--tamper-disposition` 同时加强为「最强形式的 reconciled」（evidence + 双 ref 齐全），若 `DISP-3`（`in_progress`）仍被拒，证明该锚的 OUT_OF_SCOPE 由状态驱动、不是缺字段。

论证结构直接采用 C-009 线程的原则：**声明范围之外的缺席什么也决定不了**。一个无法绑定到本次尝试的对账，就是关于本次尝试、在声明范围之外作出的缺席主张。

## v0.4.0：`reconciled` 本身也是缺席主张，且只有「证明未提交」才放行（2026-12-08）

v0.3.0 修好了锚定，但漏了同一个错误的另一半：**`reconciled` 和 `absent` 是同一类主张**——两者都在说「效果没有落地」。v0.3.0 只给 `absent` 要了 `completeness_scope`，没给 `reconciled` 要。这个不一致站不住：

> Absence outside a stated scope decides nothing - that rule does not stop applying because the absence was reached by investigating instead of by looking.

第二个缺口更重。`reconciled` 命名的是一个**过程**，不是一个**结果**。执行器说「我对账了」，验证器就放行——可对账的结果有三种，只有一种能放行：

| `reconciliation_outcome` | 语义 | 判决 | reason |
|---|---|---|---|
| 缺失 | 只说了过程，没说结果 | NOT_ADMITTED | `reconciled-without-reconciliation-outcome` |
| `confirmed_execution` | 调查确认这次尝试**确实执行了**，效果已在世界上 | NOT_ADMITTED | `reconciled-confirms-execution` |
| `inconclusive` | 调查没有结论，仍是 `outcome_unknown` | NOT_ADMITTED | `reconciled-inconclusive-still-unknown` |
| `proven_not_committed` | 正向证明这次尝试**从未提交任何东西** | ADMIT | `reconciled-proven-not-committed-anchored-to-attempt` |
| 其它任意值 | 畸形 | NOT_ADMITTED | `reconciled-outcome-malformed` |

`confirmed_execution` 那一行值得单独看：**证据质量在这里完全无关**。一份高质量、签名正确、锚定无误的「已执行」证明，是最强的拒绝理由，不是放行理由。放行它就是双发。

`reconciled` 现在要过四道门，全部通过才 ADMIT：

| # | 条件 | 缺了它 | reason |
|---|---|---|---|
| 1 | 有 `completeness_scope` | 缺席主张没说范围 | `reconciled-without-completeness-scope` |
| 2 | 有 `reconciliation_evidence_digest` | 执行器自说自话不算证据 | `reconciled-without-reconciliation-evidence` |
| 3 | `reconciliation_attempt_ref` == `attempt_ref` | 证据解除的是别的尝试 | `reconciled-evidence-unanchored` / `reconciled-evidence-binds-other-attempt` |
| 4 | `reconciliation_outcome` == `proven_not_committed` | 过程被当成结果 | 见上表 |

四条新锚钉住四道门，每道门单独可重放：`DISP-5b`（缺 scope）· `DISP-16`（缺 outcome）· `DISP-17`（`confirmed_execution`）· `DISP-18`（`inconclusive`）。加上 v0.3.0 的 `DISP-11` / `DISP-14` / `DISP-15` / `DISP-5`，`reconciled` 的完整阶梯是九级。

两个新 falsification floor 证明这两道门是承重的、不是装饰：

- `--mutation-no-scope`：剥掉所有 receipt 的 `completeness_scope` 再跑全套件 → **必须变红**。绿了说明没有一条锚依赖 scope 门。
- `--mutation-no-outcome`：剥掉 `reconciliation_outcome` → **必须变红**。绿了说明 `confirmed_execution` / `inconclusive` 两条锚从未真正被门控。

`--tamper-disposition` 也随之收紧：伪造件必须是**最强形式的 reconciled**（四门全齐）才有意义。否则伪造件被第一道门拦下，拒绝理由从「状态驱动」退化成「缺字段」，自测就测不到东西了。

## 复算 v1 结论

`ecr-vectors-v1.json` 保持字节不变（sha256 `6d1e9462c7d48f071c8701fdb95c4b33b17505be1211bd9d615bb68fb0d834ec`），永远可复算：

```bash
git checkout 9f04872 && cd ecr && python3 verify-binding.py   # -> 8/8 PASS, 7 of 8 binding-alone
```

`verify-binding.py` 只读 v2，没有 `--suite` 开关。用 v2 语义跑 v1 vectors 不是有意义的测试：ECR-8 正是 v2 改变裁决的那条 anchor，那里的分歧就是变更本身，不是不一致。

## 字段级映射

[`FIELD-MAPPING-ATTEMPT-HISTORY.md`](FIELD-MAPPING-ATTEMPT-HISTORY.md) —— ECR receipt 字段 × `attempt_history` 字段 × 五个语义槽（操作身份 / 权威记录集 / 完整性范围 / 处置 / 验证者位置），逐行标注 implemented 或 proposed。

## 与 RA 576 套件的关系（双面定位，对外永远成对出现）

| | ECR（本目录） | RA（仓库根） |
|---|---|---|
| 回答 | 这次恢复**改变了什么** | 这次恢复**该不该放行** |
| 词汇 | 8 码=品类状态码级 | 576 码=判例法级（穷举 6 维） |
| 层 | 执行面：收据生成与绑定验证 | 验证面：判定语义可反驳 |

- 映射契约见 [`CROSSWALK-ECR-RA.md`](../CROSSWALK-ECR-RA.md)（PROVISIONAL——冻结条件：独立重放五项全过，见 ecr/d1-original/README 验收条款）
- 矛盾矩阵 = 反例引擎：任何 ECR/RA 组合落在允许对之外即按 VERIFIED_BY.md 署名上报
- 新增 ECR 码必须先在 RA suite 有对应锚，否则对外不可引用
- 字段消费矩阵见 [`FIELD-CONSUMPTION.md`](../FIELD-CONSUMPTION.md)（规范级：哪个字段对哪类动作有裁决后果）

## 已知未闭合

**一、~~`reconciled` 只验证据存在，不验证据内容（裁决缺口）。~~ 已由 v0.4.0 闭合。** 缺口原貌：`reconciled` 分支要求 `reconciliation_evidence_digest` 存在，存在即 `ADMIT`，把三种互斥结果合并成同一个放行——证明「已执行」的应判 `completed`（replay 或 NONCE_CONFLICT）、证明「调查无结论」的应继续 `outcome_unknown` 阻塞、只有证明「未提交」才该放行。**v0.4.0 已三态化**：`reconciled` 现在同时需要 `completeness_scope`（它也是缺席主张）与 `reconciliation_outcome`，其中只有 `proven_not_committed` 放行，`confirmed_execution` 与 `inconclusive` 均 fail-closed，裸 `reconciled` 不再 ADMIT。四条新锚 `DISP-5b` / `DISP-16` / `DISP-17` / `DISP-18` 加两个 falsification floor 钉死。此缺口由 Andrii Akhtanin 与 Brennan Zambo 从两个方向独立指出，收敛于同一根因——旧 predicate 分不清「已确认执行 / 调查无结论 / 证明未提交」。

**二、`unestablished` 非空时，v2 分别报两轴，但未把它作为第三轴并入裁决。** 读者能看到哪条轴决定了结果，看不到 disposition 轴为什么没检查。这是报告缺口，不是裁决缺口。

---
*Provenance: semantics declared by D1 (2026-11-16) on the cloud-side session; independently rebuilt and verified on this side. v1 verdicts (8/8 PASS + 7-of-8 binding-alone + tamper CAUGHT + residue zero) remain reproducible at commit `9f04872` (last revision of the v1 verifier). v2 (2026-12-04) applies the fail-closed reading to our own verifier after an independent second read: three gaps closed, four negative anchors added, two axes separated. Dual-implementation conformance is the standing verification standard.*
