# Innovation 1 — RSG 重定位与 Phase-0 阻断计划

**Date:** 2026-08-07  
**Status:** `P0_1_P0_3_COMPLETE_G3D_INSTRUMENTATION_ONLY`

## 立即裁定

- G3-D V3 preflight 已通过，但**没有签发 authorization**，不运行 144 个 Candidate branches，也不读取 Task6 outcome。
- 原 144 坐标只保留为 instrumentation pilot contract：验证 restore、witness、hash、branch accounting；禁止把 2 parents/task 的结果当作 go/no-go 统计证据。
- `CONTACT_ORDER` 暂停作为 G3-B 主类：当前 source-template 与 geometry nominal 的 realized consumer 相同，没有独立接触时序执行器。
- 创新点一主线改为 Recovery Set Geometry（RSG）：先用已完成 source/selector cohort 做零仿真诊断，再以 source-only 规则冻结后做 held-out confirmation。
- 任务族只作为 support-scope / abstention 的作用域单位，不作为“族内泛化”主张。

## 已完成零仿真诊断

### P0-1 — S-3 反扰动混淆

输出：`outputs/c3g_phase0_diagnostics_v2/P0_1_S3_CONFOUND_REPORT.json`。
该报告是描述性审计：92 个非中性 winning-arm 代理中，49 个与注入方向相反、43 个同向；这产生了“强负向混淆”标记，但 candidate semantic polarity 只是审计代理，不是因果拟合。因此 S4 结果不能写成“语义恢复技能有效”。

### P0-3 — 全类 realized-semantics

输出：`outputs/c3g_phase0_diagnostics_v2/P0_3_REALIZED_SEMANTICS_REPORT.json`。
CONTACT_ORDER、SOURCE_SUPPORT_CHANGE、GOAL_SUPPORT_CHANGE 没有独立 consumer；SIDE_CONTACT 没有 producer/consumer/witness；DEPTH/YAW/LATERAL 只有 geometry consumer，仍没有 source-support 证据。CONTACT_ORDER 不得进入修订版 G3-B，除非先实现 contact-order consumer + runtime witness。

## Phase-0 剩余零仿真任务

P0-2 privileged pose 依赖审计、P0-4 recovery-set 离线拟合、P0-5 G3-D 功效重算、P0-6 交接后轨迹散度、P0-7 parent-level McNemar/Wilson/bootstrap 重算。全部完成并独立验证前，不运行 P1-1、G3-D formal Candidate 或新的 held-out outcome read。

## 后续路线

若 Phase-0 未触发硬停止，优先 RB-1 policy-seed resampling（12 parents × 8 seeds = 96 branches）；随后才考虑 RB-2 指令改述与 RB-3 张开夹爪后撤。RSG source-only 发现阶段冻结 K=1/K=2 规则后，才进入 held-out confirmation。
