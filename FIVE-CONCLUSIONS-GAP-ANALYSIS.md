# Brennan 五条结论 × 我方 v2 现状对照

**日期**：2026-12-04
**来源**：Brennan Zambo 线程第三轮技术结论
**目的**：分清哪些已实现、哪些是真缺口，为 v0.3.0 定范围

---

## 对照表

| # | Brennan 结论 | 我方 v2 现状（代码事实） | 判定 |
|---|---|---|---|
| 1 | 授权 ≠ 启动资格。ALLOW 只说明主体可以请求，不说明这件事跑过没有。已完成操作永远不合格；结局未知的操作在证据解决前一直不合格；新授权绝不改写已保留的处置。收据 ID 与操作身份是两个独立字段，K 在同一操作身份下索引多次尝试 | 两轴分离已落地：`binding_axis()` 只问原授权是否覆盖本次恢复，`disposition_axis()` 只问执行器保留状态是否允许新尝试，互不短路。`execution_set_matches` 拦执行集合变化。**但没有「同一操作身份下多次尝试」的索引结构**——`completed` 只是单条 receipt 上的状态，没有 operation K 把多次尝试归到一起 | **部分** |
| 2 | 缺失只在声明的完整性范围内成立，范围必须由已发布的链承诺支撑；范围之外，「没有记录」什么也不证明 | `absent` 分支强制要求 `completeness_scope`，缺失即 `NOT_ADMITTED` / `absent-without-completeness-scope`。DISP-10 是让它 load-bearing 的 negative anchor（删掉检查套件必红）。**但未校验 scope 本身是否由已发布链承诺支撑**——只要求「声明了」，没要求「声明有依据」 | **大部分** |
| 3 | `reconciled` 本身不是结果，必须有自己的结果字段：confirmed execution → `completed`；inconclusive → 仍 unknown 且继续阻塞；只有 `proven_not_committed` 才能清除前次尝试；裸 `reconciled` 一律算「未确立」 | `reconciled` 分支：有 `reconciliation_evidence_digest` → `ADMIT` / `reconciled-by-external-evidence`。**只检查证据存在，不检查证据证明了什么**。若证据实际证明「已执行」，当前实现仍会放行一个新尝试，而正确判定应是 `completed`（replay 或 NONCE_CONFLICT） | **缺口** |
| 4 | `unestablished` 列表是检查时点的不确定性：和解只解除它证据能触及的条目，触及不到的继续阻塞；已解除的进历史，不进准入闸门 | v2 vectors 里**没有 `unestablished` 字段**。文档 `ecr/FIELD-MAPPING-ATTEMPT-HISTORY.md` §Known open issue 已记：非空时两轴分报，未并入裁决。我方 12-01 帖子先提出「`unestablished` 不可省略」，但实现未跟上 | **缺口** |
| 5 | 来源证明：收据若只报「被要求检查的 pin」而不报「实际读取的字节」，等于没绑住输入；正确形状是 expected / observed 哈希并列并声明不一致 | 我方**无 receipt 生成路径**：`ecr/verify-binding.py` 和 `recovery_admission/verify_recovery.py` 都是 verifier，读固定路径、输出 PASS/FAIL，不生成收据、不写 hash/commit 进产物。`recovery-admission-report.json` 只有统计，零 hash。**形态不存在，但规则已记为设计约束** | **不适用 / 已记录** |

---

## 关键发现：第 3 条与 Andrii 第 2 条是同一个缺陷

两个独立复核者，不同方向，落到同一个点：

- **Andrii**：`reconciled + proven_not_committed + unestablished:["outcome"]` → IN_SCOPE、verified、`unestablished` 清空。问题：「这个列表是当前不确定性，还是要消除的历史不确定性？」
- **Brennan**：`reconciled` 本身不是结果，必须有自己的结果字段，三态命名。

同一个根因：**当前 predicate 无法区分「已确认执行 / 调查无结论 / 证明未提交」**。两人独立收敛，这是强信号，不是单点意见。

## 第 3 条缺口的精确形态

当前代码（`ecr/verify-binding.py`，`disposition_axis()`）：

```python
if state == "reconciled":
    if not r.get("reconciliation_evidence_digest"):
        return "NOT_ADMITTED", "reconciled-without-reconciliation-evidence"
    return "ADMIT", "reconciled-by-external-evidence"
```

问题：`reconciliation_evidence_digest` 只证明**存在**一份证据，不证明这份证据**说了什么**。三种情况被合并成一个 ADMIT：

| 证据实际证明 | 当前判定 | 应有判定 |
|---|---|---|
| 已执行 | ADMIT 新尝试 | `completed`（replay / NONCE_CONFLICT） |
| 调查无结论 | ADMIT 新尝试 | 仍 `outcome_unknown`，继续阻塞 |
| 证明未提交 | ADMIT 新尝试 | ADMIT（唯一合法路径） |

三种情况里只有一种该放行，当前实现三种都放行。

## v0.3.0 建议范围（待主人拍板）

1. **`reconciliation_outcome` 三态化**（第 3 条，最高优先）——`confirmed_execution` / `inconclusive` / `proven_not_committed`，配 scope。裸 `reconciled` 不再 ADMIT。
2. **`unestablished` 拆字段**（第 4 条）——`unestablished_inputs`（历史，逐条解除）+ `unresolved`（当前，准入闸门）。与 Andrii 已给的设计答案一致。
3. **`completeness_scope` 加依据校验**（第 2 条收尾）——scope 必须由已发布链承诺支撑，不只是声明存在。
4. **operation identity 与多尝试索引**（第 1 条）——收据 ID 与 operation K 分离，同一 K 下多次尝试可追溯。这条改动最大，可单独一版。
5. 第 5 条不产生代码改动，保持设计约束记录。

**配套 negative anchors**：每加一条检查，必须加一条删掉检查就必红的 anchor（现有 DISP-10..13 是范例）。Brennan 已给回归清单方向：缺历史、权威缺失、各和解结果、矛盾未知、检查器实际读的源字节。

---

## 对 Brennan 的回应（要点）

他点名请求：「land the fail-closed readings in verify-binding, send the new pin, and I will re-run the second read against it.」

**这件事已经做完了。** ECR-8 / DISP-1 / DISP-5 三处 fail-closed 已落进 `ecr/verify-binding.py`，验证 binding 8/8、disposition 13/13，tag `v0.2.0` 已打（`e75be69`）。pin 就是 `v0.2.0`，**待 push**（外发等主人一句）。

他给的五条里，第 2 条已实现大半、第 5 条不适用但规则已记；第 3、4 条是真缺口，属于 v0.3.0，不在这个 pin 的范围内。回信要把这条界线说清楚，不能让第二读跑完才发现范围错位。
