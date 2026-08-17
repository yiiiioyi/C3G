# C3G-P1-T5-R4

## One-Time Authorization and Full-432 Blind Formal Restart

### 用户明确授权

授权基于已经通过的：

```text
P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION
```

从全新的正式输出目录开始，按原冻结 execution order 单次执行：

```text
18 V3 parents × 8 arms × 3 repeats = 432 formal branches
```

本次执行必须从 execution-order item 1 开始。

---

## 授权范围

允许：

1. 创建 one-time authorization artifact；
2. 正式执行 T0；
3. 执行完整 432 branches；
4. completion independent validation；
5. realized trajectory/effective-K audit；
6. frozen metrics aggregation；
7. frozen scientific route publication；
8. post-publication read-only audit。

禁止：

* 复用旧 65 branches；
* 复用旧 incomplete branch；
* 复用历史 72 K8 branches；
* 读取旧 R1/R2 outcome；
* 自动 retry；
* 修改 perturbation vector；
* 修改 Candidate mapping；
* 修改 fraction、K2、metrics、threshold 或 route precedence；
* 训练 Selector、Critic 或 Opportunity Head；
* 修改 Generator；
* 运行 Calibration 或 Locked。

---

## R4-T0：Authorization Lock

授权 artifact 必须锁定：

* 用户授权原文；
* R3 protocol status SHA256；
* R3 independent validation SHA256；
* blind-view SHA256；
* blind-access-log SHA256；
* blindness-test report SHA256；
* service stability/equivalence SHA256；
* Full-432 restart protocol SHA256；
* guarded runner SHA256；
* exact-vector contract及18个sidecar hashes；
* execution-order SHA256=`1767adc...21be96`；
* frozen service identity；
* fresh output/work paths。

授权前必须满足：

```text
simulator reset=0
env.step=0
formal provider inference=0
formal Candidate execution=0
old outcome read=0
```

---

## R4-T1：Formal Execution Preflight

验证：

1. R3 authoritative status exact；
2. BlindArtifactReader forbidden access=0；
3. old branch-directory access=0；
4. execution order exact；
5. formal workload=432；
6. historical reuse=0；
7. R1 prefix reuse=0；
8. incomplete branch reuse=0；
9. exact vectors=18/18；
10. parent reconstruction authority exact；
11. Candidate mapping exact；
12. fraction=0.50；
13. repeats=3；
14. K2 `[1,5]` exact；
15. service health/identity PASS；
16. service identity exact；
17. timeout=120 seconds；
18. output/work paths fresh；
19. CPU Guard PASS；
20. Selector/Critic/Opportunity/Generator mutation/Calibration/Locked=0。

全部通过后发布：

```text
P1_T5_R4_FULL_432_EXECUTION_READY
```

---

## R4-T2：Formal 432-Branch Execution

严格按冻结顺序执行。

每个 branch：

1. canonical loader 读取 exact vector；
2. exact reconstruct V3 parent；
3. closure/observation identity check；
4. 执行冻结 Candidate；
5. Candidate fraction=0.50；
6. handoff to frozen π0.5；
7. terminal rollout；
8. 保存 source/full/executed-prefix action；
9. 保存 realized state/contact/event trajectory；
10. 保存 terminal outcome；
11. 原子发布 branch bundle和manifest；
12. terminal 后 env.step/provider request=0。

不得因任何科学负结果中止实验。

---

## Infrastructure Hard Stop

以下情况立即停止：

* service timeout或connection failure；
* identity drift；
* parent/restore mismatch；
* action rejection；
* simulator exception；
* filesystem corruption。

停止时：

* 保存完整正式 prefix；
* 保存 incomplete failure scene；
* incomplete branch 排除；
* automatic retry=false；
* 不生成 metrics；
* 不发布 scientific route；
* 等待新的显式 recovery authorization。

---

## R4-T3：Independent Completion Validation

仅在 432/432 完成后运行。

独立验证：

* 432 unique coordinates；
* 18×8×3 exact；
* execution order exact；
* all branch manifests/files exact；
* parent/vector/closure/observation identity exact；
* three-repeat stability；
* service identity exact；
* infrastructure failure=0；
* action rejection=0；
* post-terminal env.step=0；
* post-terminal provider requests=0；
* historical/prefix/incomplete reuse=0；
* forbidden outcome access before completion=0；
* training/mutation/Calibration/Locked=0。

---

## R4-T4：Realized Effective-K Audit

计算：

* realized action hashes；
* executed-prefix hashes；
* state-trajectory hashes；
* contact/event hashes；
* terminal outcome identity；
* Candidate 2/7 realized equivalence；
* parent-level realized unique classes；
* realized `K_eff`；
* duplicate ratio。

Formal K 始终为 8。

---

## R4-T5：Metrics and Route

严格使用已经冻结的指标和 precedence，比较：

* Base；
* Candidate 1；
* Candidate 5；
* strongest fixed；
* K2 `[1,5]`；
* random non-Base；
* uniform intervention；
* Oracle@8。

发布唯一科学路线：

```text
P1_FIXED_OR_MINIMAL_PORTFOLIO_SUFFICIENT
P1_PARENT_CONDITIONED_SELECTOR_JUSTIFIED
P1_GENERATOR_EXPANSION_JUSTIFIED
P1_OPPORTUNITY_INSUFFICIENT
```

路线发布后执行独立重算和 post-publication audit，并立即停止，不自动进入下一阶段。
