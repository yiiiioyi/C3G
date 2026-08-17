# C3G Innovation 1 — CONTACT_ORDER 后续实验计划 V3

**Plan date:** 2026-08-07  
**Status:** `G3_A_TASK3_NEGATIVE_RECONCILED_G3_B_PASS_G3_C_V2_PASS_G3_D_PREFLIGHT_NEXT`  
**Scope:** simulation-only, CPU-only, frozen provider, no world model, no online RL.

## 当前结论边界

目前可以防守的结论只有：

1. Task3 的 30-row Base-only source expansion 没有得到 stable success；失败记录已完整保留。
2. CONTACT_ORDER 的两个 source tasks（Task4、Task5）和两个 disjoint held-out targets（Task6、Task7）
   已完成 outcome-blind split freeze 和独立验证。
3. G3-C V2 证明 Generator 的 semantic producer/consumer/runtime witness contract 可在
   Task4/5/6/7 上编译；每个 task 的 `K=9` 名义声明经 exact quotient 变为 `K_eff=7`，其中
   source-template Task4、source-template Task5 与 geometry nominal 的重复行为被显式保留。

G3-C 没有执行 Candidate rollout，也没有读取 target outcome。因此，当前仍不能声称
`CONTACT_ORDER` 的 zero-shot utility、Rescue/Harm gain 或跨任务泛化成立。

## 后续实验总览

```text
G3-D-PREFLIGHT
    └─ independent validation PASS + new bounded authorization
         ↓
G3-D PILOT: Task4 source + Task5 source + Task6 held-out target
    └─ outcome read only after frozen arm/order/selection map
         ↓ conditional gate
G3-E CONFIRM: Task7 held-out target (same frozen Generator and analysis)
    └─ held-out gain / geometry-only / shuffled control / Harm gate
         ↓
claim supported OR semantic-transfer-not-supported negative route
```

## 实验 1：G3-D PILOT PREFLIGHT（下一小任务，不读 outcome）

目标是把 144-branch pilot 变成可执行、可审计的冻结协议，而不是提前跑结果。

必须冻结并独立验证：

- task roles：Task4/Task5 为 source sanity rows，Task6 为 primary held-out target；
- parent materialization：每 task 2 个 parent，固定 `episode_index`、environment seed、
  reset/closure/observation identity 和 source/target asset hashes；
- arm order（K=8）：
  `Base`、`SOURCE_TEMPLATE_TASK4`、`SOURCE_TEMPLATE_TASK5`、`GEOMETRY_NOMINAL`、
  `GEOMETRY_LATERAL_NEG`、`SHUFFLED_BLIND_SOURCE`、`ABSTAIN_TO_BASE`、`ORACLE@K`；
- repeat count：每 branch 3 repeats；repeat 是 stability evidence，不是独立样本；
- branch order：task → parent → arm → repeat，不能被任何 target field 改写；
- metrics schema：Rescue、Harm、Tie、coverage/abstention、realized `K_eff`、witness rate、
  ranking stability、exact paired outcome rows；
- accounting：注册坐标为 `3 × 2 × 8 × 3 = 144`。`ORACLE@K` 是 analysis-only upper bound，
  不得作为 deployable Candidate；协议必须明确 physical rollout branch 与 analysis-only row 的
  计数，避免把 Oracle 当作实际执行。

preflight 的 hard stop：任一 parent restore/identity 不通过、source/target overlap、arm hash 或
order hash 漂移、Candidate/target outcome 在 selection freeze 前出现、或 `ORACLE@K` 被错误执行。

输出建议：

- `outputs/c3g_g3_contact_order_pilot/v1/G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1.json`
- `.../G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json`
- 一次性 `.../G3_CONTACT_ORDER_PILOT_AUTHORIZATION_V1.json`

## 实验 2：G3-D 144-branch pilot（仅在 preflight + authorization 通过后）

唯一科学问题：source-template Generator 是否在一个完全 held-out 的 CONTACT_ORDER task 上
产生优于 Base 且不是 geometry-only 假象的行为增益？

执行条件：

- frozen provider、frozen Generator V2、frozen candidate order、frozen thresholds；
- target Task6 的 terminal success label 只能在所有 branch 的 action/trace/hash 已原子发布后读取；
- 先收集完整 outcome-blind manifest，再执行一次 outcome read；不允许逐 branch 读结果后调整后续顺序；
- source Task4/Task5 仅用于 source-side executability/sanity，不把它们的 success 结果冒充 held-out
  evidence；
- 保留所有 failure、timeout、unstable 和 abstention 记录；不自动 retry。

primary estimands：

- `Δ_success = success(source-template) − success(Base)`（target Task6）；
- source-template 与 equal-budget geometry-only 的 paired difference；
- shuffled/blind source negative control 的 gain；
- Harm 相对 Base、coverage/abstention、realized `K_eff`、semantic witness rate；
- parent-level exact paired table，repeat-level一致性只作为稳定性证据。

G3-D pilot 不通过时，立即登记：

`INNOVATION1_SEMANTIC_TRANSFER_NOT_SUPPORTED_PILOT_FAIL`

并停止 G3-E、新 Generator 搜索和新 Selector；若 geometry-only 仍有帮助，只能把贡献降级为
`BOUNDED_GEOMETRY_BASED_BASIN_STEERING`。

## 实验 3：G3-E confirmatory held-out fold（条件执行）

只有 G3-D 同时满足以下 preregistered gate 才执行 Task7：

1. source-template 在 Task6 上相对 Base 有正向 held-out gain；
2. source-template 严格优于 matched geometry-only control；
3. shuffled/blind source control 不复现同方向增益；
4. Harm 不超过预注册上限，且不是靠近乎全 abstain 获得；
5. semantic witness rate 和 `K_eff` contract 通过；
6. 没有 protocol、threshold、候选顺序或 Generator hash 漂移。

G3-E 使用完全相同的 Generator、arm map、repeat 规则和分析代码，只将 held-out target 换成
Task7。Task7 的结果决定能否报告“至少两个 held-out targets 上稳定”的窄化泛化结论。

## 最终判定

只有同时满足以下条件，才发布：

`INNOVATION1_ZERO_SHOT_GENERALIZATION_SUPPORTED_CONTACT_ORDER`

- Task6 和 Task7 均有 held-out gain；
- 两个 target 上都优于 geometry-only；
- shuffled/blind control 不产生相同 gain；
- Harm 合格、abstention 不是近乎全覆盖；
- K_eff、runtime witness、action/state/contact hash 全部通过。

否则发布：

`INNOVATION1_SEMANTIC_TRANSFER_NOT_SUPPORTED`

并关闭同一 outcome 上的第四次 Generator/Selector 搜索。Task3 的负分支和 G3-C V1 selector
失败必须作为 appendix/negative evidence 保留，不能删除或改写成成功前置条件。

## 明确关闭项

- B3 formal、OETA formal、新 Selector、B3/OETA parent gate recovery：继续关闭；
- target demonstration、k-shot adaptation、online RL、world model、真机：不在本计划范围；
- 不允许用 Task6/Task7 outcome 反向修改 CONTACT_ORDER split、阈值、候选顺序或 source library。
