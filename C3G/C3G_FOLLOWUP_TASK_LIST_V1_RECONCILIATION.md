# C3G 后续任务清单 v1.0 — 执行状态对齐

**Date:** 2026-08-07  
**Authority:** 用户提供的 `C3G 后续任务清单 v1.0`（状态为 `DRAFT — 待人工审阅后逐 Phase 冻结`）  
**Decision:** `DRAFT_ACCEPTED_NO_PHASE_AUTHORIZATION`

## 已接受的路线变更

- 原 G3-A~G3-E 的顺序与规模不再作为当前执行授权；G3-D V3 preflight 仅保留为 instrumentation evidence，未签发 Candidate authorization。
- G3-B 的 `CONTACT_ORDER` 选择暂停，直到存在独立 contact-order consumer 与 runtime witness。
- Phase 1 及以后所有科学执行保持关闭，直到 Phase 0 被逐项正式冻结、运行并独立验证。
- 任务族只可用于 support scope / abstention 作用域，不能作为泛化性主张的替代证据。

## 与既有工件的对齐

| 项目 | 当前事实 | 对 v1.0 的处理 |
|---|---|---|
| G3-A Task3 | 已终态：30 parent / 60 Base branch、0 stable success | 已完成的负分支；不“暂停”或重跑，不追加 source search |
| G3-D V3 | parent preflight PASS，provider/Candidate/target outcome 全为 0 | 仅 instrumentation；无 authorization、无 formal pilot |
| P0-1 V2 | 49 opposite vs 43 same 的 semantic-polarity proxy | **PRELIMINARY，非阻断结论**：缺 C1..C7 向量定义、按 family 的秩相关与置换 p 值 |
| P0-3 V2 | 8 类静态三态表；CONTACT_ORDER consumer=false | **PRELIMINARY，非阻断结论**：需冻结 input manifest、逐类源码 consumer audit 与独立 validator |
| 容差 K_eff | 现有 G3-C 只正式报告 exact-hash `K_eff=7` | `3/5/3` 是 v1.0 需要正式复算/冻结的要求，尚非当前 G3-C 主结论 |

## 允许的下一步

只允许 Phase-0 的正式化工作：

1. P0-1 V3：冻结 S4 input manifest、C1..C7物理向量表、winning-arm tie rule；输出分层列联表、秩相关及固定-seed permutation test。
2. P0-3 V3：冻结 8 类声明、executor/controller source hashes 与 witness input；独立 validator 不得 import audit runner。
3. P0-2/P0-4/P0-5/P0-6/P0-7 以零仿真、versioned output 完成。

在以上工作通过人工审阅并冻结后，才可新建 P1-2 INFRA preflight；P1-1/RB-1 仍未授权。
