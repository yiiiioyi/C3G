# C3G 当前进度快照

更新时间：本次任务（2026-08-07）

> 本文件是便于快速阅读的进度摘要；完整、不可覆盖的事实记录仍以
> [`C3G_PROGRESS.md`](./C3G_PROGRESS.md) 为准。

## 当前总状态

- 项目范围：C3G-Sim 仿真-only。
- 当前主线：Innovation-1 / CONTACT_ORDER 机制路线。
- 科学闸门：S4/Candidate 结果必须原样保留；不得自动重试、不得事后挑选 arm。
- 新仿真、Candidate 执行和 target outcome 读取：在 Phase 0 全部关键门完成前暂停。
- G3-D：已有 instrumentation preflight 证据，但尚未取得新的科学执行授权。

## 已完成：P0-2 特权依赖审计

状态：`P0_2_PRIVILEGED_DEPENDENCY_CONFIRMED_DEVELOPMENT_UPPER_BOUND`

- 冻结 S4 telemetry 显示 C1–C7 各 162 行全部读取 object pose 与 graph target；七个臂均为
  `RUNTIME_PRIVILEGED`。
- 当前 candidate generator 仍直接读取 simulator object pose/quaternion。
- 因此 S4 C1–C7 的表现仅能称为开发上界；必须有非特权 comparator 才能主张可部署性能。

证据：

- `outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_DEPENDENCY_AUDIT.json`
- `outputs/c3g_phase0_followup_v1/P0_2_PRIVILEGED_DEPENDENCY_INDEPENDENT_VALIDATION.json`

## 已完成：P0-5 G3-D 功效审计

状态：`P0_5_G3D_UNDERPOWERED_FOR_TASK_LEVEL_INFERENCE_INSTRUMENTATION_ONLY`

- 原设计每 task 只有 2 个独立 parent；即便 2/2 均为 benefit discordant，单侧 exact McNemar
  p 仍为 `0.25`。
- 6-parent pooled 也仅在 6/6 全部同向时才可到达 `p=1/64=0.015625`，尚未计入 Holm 校正。
- G3-D 因此仅保留为 instrumentation，不得作为科学 go/no-go。

证据：

- `outputs/c3g_phase0_followup_v1/P0_5_G3D_POWER_AUDIT.json`
- `outputs/c3g_phase0_followup_v1/P0_5_G3D_POWER_INDEPENDENT_VALIDATION.json`

## 已完成：P0-7 统计口径重算

- C2 vs Base：`22/54 → 43/54`；rescue=26、harm=5、净 discordant=21，单侧 exact McNemar
  `p=9.609758853912354e-05`。
- C1=51/54 仅为 post-S4 exploratory；K2 [1,5] 的 union=52/54，两个组件合计 2 个单臂
  harm event，但 union 本身不伤害 Base-success parent。
- K_eff 使用 tolerance-aware `3/5/3`，exact-hash K=7 仅入附录。

证据：

- `outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT.json`
- `outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT_INDEPENDENT_VALIDATION.json`
- `outputs/c3g_phase0_followup_v1/p0_7_attempt1_failure_archive/`

## 已完成：P0-4 恢复集离线数据可用性审计

状态：`P0_4_UNIFIED_DATASET_CONTRACT_INCOMPLETE_FAIL_CLOSED`

- R6/S4 有扰动方向与幅度字段，但 F4/F5 没有共同可对齐的 perturbation contract。
- 四个数据源也没有共同 observable residual vector；因此不能合法拟合 S-1/S-2，也不能据此削减
  Phase-2 扫描预算。

证据：

- `outputs/c3g_phase0_followup_v1/P0_4_RECOVERY_SET_AVAILABILITY_AUDIT.json`
- `outputs/c3g_phase0_followup_v1/P0_4_RECOVERY_SET_AVAILABILITY_INDEPENDENT_VALIDATION.json`

## 本轮已完成：P0-1 反扰动 confound 审计

### 1. 输入契约审计

状态：`P0_1_UNRESOLVED_COORDINATE_FRAME_CONTRACT_FAIL_CLOSED`

- 对冻结 S4 数据做零仿真、零 provider、零 Candidate、零 outcome-read 审计。
- 已确认 parent inventory 含 world/object perturbation 向量，candidate contract 含
  `T_bowl_eef` 目标变换。
- 冻结协议没有定义 object-to-EEF 变换到 world-frame candidate direction 的坐标转换/降维规则，
  因此不能合法计算方向关联，也不能标记 `CLEAN`、`CONFOUNDED` 或 `PARTIAL`。

证据：

- `outputs/c3g_phase0_followup_v1/P0_1_CONFOUND_INPUT_CONTRACT.json`
- `outputs/c3g_phase0_followup_v1/P0_1_CONFOUND_INPUT_CONTRACT_INDEPENDENT_VALIDATION.json`

### 2. 适用性复核

状态：`P0_1_NOT_APPLICABLE_FROZEN_S4_WINNER_NOT_CARTESIAN_DIRECTIONAL_OPERATOR`

- 冻结 selector 在 54 个 parent 中选择 arm 2 共 48 次、arm 1 共 6 次。
- 48 个 arm-2 选择相对 nominal reference 的 contact translation 均为零。
- 当前 S4 主 arm 的关键区别是 `preclose-then-contact` / `CONTACT_ORDER` 语义，
  不是有方向的 Cartesian counter-perturbation。
- 因而任务包要求的“winning-arm 方向 × 注入方向”检验对当前 S4 主臂不适用，不能据此作科学闸门判定。

证据：

- `outputs/c3g_phase0_followup_v1/P0_1_APPLICABILITY_AUDIT.json`
- `outputs/c3g_phase0_followup_v1/P0_1_APPLICABILITY_AUDIT_INDEPENDENT_VALIDATION.json`

## 已完成：P0-3 reconciliation

P0-3 reconciliation 已完成，独立验证通过。冲突已解析为：G3-C V2 的 `consumer` 只证明共享
controller 被调用；它不是 CONTACT_ORDER 的语义专用消费者。source-template 与
`GEOMETRY_NOMINAL` 在每个 task 上的 action prefix、target transform 和 execution signature
hash 一致，因此 CONTACT_ORDER 仍不具备独特 executable/runtime semantic witness，
`g3b_contact_order_allowed=false`。

8 类矩阵结果：`DEPTH_OFFSET`、`WRIST_ORIENTATION_OFFSET`、`LATERAL_OFFSET` 满足三项条件；
其余五类不具备 G3-B 资格。

相关证据：

- `outputs/c3g_phase0_diagnostics_v2/P0_3_REALIZED_SEMANTICS_REPORT.json`
- `outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json`
- `scripts/run_c3g_phase0_diagnostics_v1.py`
- `c3g/candidates/eqcrg_v2.py`
- `outputs/c3g_phase0_followup_v1/P0_3_RECONCILIATION_AUDIT.json`
- `outputs/c3g_phase0_followup_v1/P0_3_RECONCILIATION_INDEPENDENT_VALIDATION.json`

## 下一步

1. 完成其余 Phase-0 零仿真任务 P0-2/P0-4/P0-5/P0-6/P0-7，并逐项独立验证。
2. 在全部 Phase-0 全局门明确通过前，不启动任何新的 Candidate 或 outcome science execution。

## 计数与合规

- 本轮 P0-1：仿真 `0`；provider requests `0`；Candidate executions `0`；target outcome reads `0`。
- 独立验证：P0-1 两项 validator 均 `PASS`。
- 失败和阻塞证据均保留；未执行事项明确标记为 `NOT AUTHORIZED` 或 `PENDING`。
