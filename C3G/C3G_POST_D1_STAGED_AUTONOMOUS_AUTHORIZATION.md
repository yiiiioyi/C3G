# C3G Post-D1 Staged Autonomous Research Authorization

**版本日期：** 2026-08-02  
**用户授权原文：** “帮我建立一个任务树看后续的实验，如果有授权就给授权，在验证selector的过程中，如果成功就继续执行，不成功也不要暂停再找别的方法执行”  
**授权状态：** `POST_D1_STAGED_AUTONOMOUS_RESEARCH_AUTHORIZED`  
**关联任务树：** `C3G_POST_D1_EXPERIMENT_TASK_TREE.md`

## 1. 授权解释

本授权允许在预注册 gate 内连续推进，不要求每个科学负结果都返回用户再次授权：

- Selector gate 成功：自动进入下一已定义阶段；
- Selector gate 科学失败：永久保存负证据，自动进入下一条预注册替代研究方法；
- 基础设施失败：硬停止受影响的 formal execution，不自动重试；
- 任何 locked outcome 都不得用于选择、修改或重跑方法。

“继续找别的方法”不表示允许在同一数据上无限模型搜索。替代方法数量、顺序、数据边界和最大工作量由本文件冻结。

## 2. 已授权阶段

### Stage A — 证据锁定与协议

授权：

1. 锁定 S4/S5/S6、D0/D1、Idea Spark negative audits；
2. 发布 Post-D1 protocol、task state machine 和 independent validators；
3. 冻结 C1 strongest-fixed reference 与 `[1,6]` opportunity-only interpretation；
4. 更新进度文件。

资源边界：simulator=0，provider=0，Candidate=0。

### Stage B0/B1 — 三任务兼容性与 executable-contract 审计

授权：

- simulator reset/restore；
- passive stability steps；
- frozen provider health/identity/fixed-action probes；
- observation/contact/support/closure identity；
- producer-consumer-runtime-witness audit；
- Generator V1 history lock 和 outcome-blind Generator V2 contract preparation。

禁止读取 Candidate outcome 或修改 frozen historical evidence。

### Stage B2 — Cross-task falsification pilot

仅当 B0/B1 独立 preflight PASS 时，授权单次：

```text
3 tasks × 2 outcome-blind parents × 8 formal arms × 3 repeats
= 144 branches
```

要求：fresh output、frozen order、no reuse、no automatic retry、独立 completion validation。

若 B2 科学 PASS，授权准备并单次执行 B3：

```text
3 tasks × 18 outcome-blind parents × 8 arms × 3 repeats
= 1296 branches
```

B3 必须在新 protocol、fresh output 和 independent preflight 全部 PASS 后启动。

### Stage C — Selector Method S1

方法 S1：`frozen-policy internal-evidence C1-anchored selector`。

授权：

1. C0 provider signal-access audit；
2. 在冻结 parent observations 上进行 provider-only probes；
3. 不 `env.step` 地提取 observation novelty、action dispersion/entropy、inter-chunk discrepancy 与 C1/C6 alignment；
4. 在 existing-54 上运行预注册 grouped OOF diagnostics；
5. exact permutation、leave-family-out、leave-sign-out 和 independent validation。

若 G-C1 PASS，自动进入 Stage D。若失败，不暂停，进入 Method S2。

### Stage D — 风险合同

只在 S1 或后续 selector method 的可分性 gate PASS 后授权：

- conditional Rescue/Harm estimand；
- one-sided simultaneous bounds；
- Abstain/fallback-to-C1；
- synthetic truth-table 和 Monte Carlo operating-characteristic experiments；
- independent validator。

若合同 PASS，进入 Stage E；若失败，保存证据并进入下一 selector method，不在相同 cohort 上调阈值重跑。

### Stage E — 54-parent independent development cohort

只在风险合同 PASS 后授权 outcome-blind 注册、exact restore/passive validation 和冻结预测。Formal execution 最大范围：

```text
54 parents × 5 physical arms × 3 repeats = 810 branches
physical arms = Base, C1, C2, C5, C6
```

- proposed Selector outcome 由 outcome 前冻结的 C1/C6 prediction 映射到对应 branch；
- K2 `[1,5]` 和 Oracle@{1,6} 由预注册 paired definitions 聚合；
- 不为 Selector 事后选择较优 branch；
- single execution、fresh output、no automatic retry。

若 G-E1 PASS，自动进入 F preparation；若失败，进入下一研究方法或保底 audit route。

### Stage F — 108-parent locked confirmatory cohort

只在 G-E1 PASS、power audit PASS、Generator/Selector/contracts/thresholds/predictions 全冻结且 independent authorization validator PASS 后授权单次：

```text
108 parents × 5 physical arms × 3 repeats = 1620 branches
```

若 power audit 指出 108 不足，不得自动扩大到 162；必须先发布 power failure 和新 workload proposal。F 不自动 retry，不允许 locked outcome 后修改任何方法。

## 3. 预注册替代方法梯队

### S1 — Frozen-policy internal evidence

输入：零环境动作下的 policy embedding/OOD、action-chunk uncertainty、temporal consistency 和 candidate-policy alignment。  
目的：判断新信息是否能区分 C6 Rescue 与 Harm。  
失败状态：`S1_INTERNAL_EVIDENCE_SELECTOR_FAILED`。

### S2 — Outcome-blind bounded diagnostic probe

只有 S1 失败才启动。先进行新的 literature/collision audit 和 executable-contract design。方法要求：

- probe 与 C1/C6 outcome 无关；
- probe 在选择前产生额外 observation/contact evidence；
- probe action 有固定安全边界和 passive fallback；
- 旧 54 outcomes 只能用于提出假设，不能用于确认；
- 使用 fresh outcome-blind pilot parents；
- 最小 falsification pilot 上限 `≤144` physical branches。

禁止复活既有 Idea Spark 已否决的循环 event-window label design。  
失败状态：`S2_DIAGNOSTIC_PROBE_SELECTOR_FAILED`。

### S3 — Outcome-blind Generator-V2 opportunity redesign

只有 S2 失败才启动。研究问题从“选择现有 C1/C6”转为“可执行候选集合是否缺乏可学习的互补结构”。允许：

- 根据 contract、geometry、contact mechanics 和 runtime witness 重新定义 V2 candidates；
- 合并 realized duplicate classes；
- 在任何 Candidate outcome 前冻结新的 generator rule；
- 先做 `≤144` branches 的 fresh falsification pilot。

禁止根据旧/新 Candidate outcomes 保留赢家、删除输家或扩张 K。  
失败状态：`S3_GENERATOR_V2_OPPORTUNITY_REDESIGN_FAILED`。

### S4 — Scientific fallback，不再搜索 Selector

若 S1–S3 全部失败，Selector branch 唯一终态为：

```text
SELECTOR_NOT_SUPPORTED_AFTER_THREE_PREREGISTERED_METHODS
```

此时不暂停整体研究，自动继续 B 主线：cross-task executable-library audit、realized quotient、baseline-ranking stability 和论文/数据集闭环。不得生成第四个同数据 Selector。

## 4. 自动续行状态机

```text
A PASS
→ B0/B1 + C0

C/S1 PASS → D PASS → E PASS → F
C/S1 FAIL → S2 fresh pilot
S2 PASS   → D2 → E2 → F2
S2 FAIL   → S3 fresh pilot
S3 PASS   → D3 → E3 → F3
S3 FAIL   → close Selector → continue B audit paper

B2 PASS → B3
B2 FAIL → restrict audit claim, continue C/S ladder
```

科学负结果会触发下一分支；基础设施、identity、restore、provider、filesystem 或 action-contract failure 会硬停止相关 execution，并保留完整现场。

## 5. 全局禁止

- 删除、覆盖或改名历史失败与负证据；
- automatic retry；
- branch-level random split；
- repeats 作为独立样本；
- parent ID/hash/outcome/future fields 作为 Selector feature；
- 在 locked outcome 后改 Generator、Candidate、Selector、threshold、metric 或 route；
- 在相同数据上无限更换模型；
- 用 Oracle union 冒充可部署 Selector；
- 把未消费 semantic token 计作新 candidate class；
- 自动扩大 F workload；
- Calibration/Locked 与 protocol 未冻结时提前执行。

## 6. 当前可立即启动的首批任务

```text
A0-A3 evidence/protocol lock
→ B0/B1 three-task runtime + contract audit
→ C0 frozen-policy signal-access audit
```

B2、C1-C3 仅在各自 preflight PASS 后自动进入。本授权不改变任何既有 S6、D0 或 D1 scientific result。
