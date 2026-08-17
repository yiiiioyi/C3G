# C3G Post-D1 Experiment Task Tree

**版本日期：** 2026-08-02  
**状态：** `STAGED_RESEARCH_ACTIVE_B2_C0_RECOVERIES_AWAIT_EXPLICIT_AUTHORIZATION`  
**当前证据起点：** D0/D1 已完成；C1=`51/54`，C6 相对 C1 为 3 Rescue / 7 Harm；现有静态 pre-action 特征不可分；风险合同与旧 108-parent cohort 均未获授权。

## 1. 总目标

建立一个至少满足二区审稿要求、同时保留一区扩展可能性的闭环：

1. **保底科学主线：** 证明 nominal recovery library、realized controller behavior 与 fixed-baseline ranking 之间的系统性差异是否跨任务存在。
2. **条件创新主线：** 只有当新增的冻结策略内部信号能区分 C6 Rescue 与 Harm 时，才推导 C1-anchored selective-intervention risk contract。
3. **禁止旧路线复活：** 不使用 D1 已失败的 type/severity/sign 静态 lookup 或同类低容量模型直接启动 108-parent cohort。

建议论文问题改为：

> 在冻结下游机器人策略中，声明的恢复候选是否对应真实、不同且可复现的控制行为；若存在互补候选，冻结策略的 pre-outcome internal evidence 是否足以安全地判断何时偏离最强 fixed baseline？

## 2. 核心变量与判定

对 parent `p`，令三重复一致后的成功指标为：

```text
Y_p(c) ∈ {0,1},  c ∈ {C1,C6}
Δ_p = Y_p(C6) - Y_p(C1) ∈ {-1,0,+1}
```

- `Δ=+1`：C6 Rescue；
- `Δ=-1`：C6 Harm；
- `Δ=0`：tie；
- 默认动作永远是 C1；只有新增证据满足冻结 gate 才允许选择 C6。

候选选择器的目标不是预测一般 success，而是估计：

```text
r(x) = P(Δ=+1 | x)
h(x) = P(Δ=-1 | x)
v(x) = r(x) - λ h(x)
```

其中 `x` 只能包含决策时可获得的 pre-outcome evidence，`λ>1` 为预注册 Harm 代价。

## 3. 总任务树

```text
C3G Post-D1
├── A. 证据与论文主张重置
│   ├── A0 冻结 D0/D1/S6 证据
│   ├── A1 将 C1 登记为 strongest audited fixed baseline
│   ├── A2 将 [1,6] 登记为 opportunity ceiling，而非策略
│   └── A3 预注册两条互不污染的研究主线
│
├── B. 保底主线：跨任务 executable-library audit
│   ├── B0 三任务 runtime compatibility gate
│   ├── B1 candidate producer-consumer-witness audit
│   ├── B2 6-parent/task 小型可行性实验（144 branches）
│   ├── G-B1：是否存在可复现的 nominal/realized mismatch？
│   ├── B3 54-parent 跨任务正式 audit（1296 branches）
│   ├── B4 独立 quotient / ranking / repeat validator
│   └── G-B2：形成 audit/integrity paper 或停止宽泛主张
│
├── G. Generator 生命周期与泛化冻结
│   ├── G0 Generator V1 历史冻结（只保留现有证据）
│   ├── G1 outcome-blind executable-contract V2 修复
│   ├── G2 在 E cohort 注册前冻结 Generator V2
│   ├── G3 冻结 unsupported task/family fallback
│   └── G4 在 F cohort 前冻结完整 system hash
│
├── C. 条件创新主线：新增信息可用性与可分性
│   ├── C0 frozen-policy signal access audit
│   ├── C1 existing-54 outcome-blind feature extraction
│   ├── C2 discordant-only signal diagnostic
│   ├── C3 grouped OOF selective-decision diagnostic
│   └── G-C1：新信号是否在 zero/new-low-Harm 下超过 C1？
│       ├── NO → 关闭 Selector；不推导合同；不建 cohort
│       └── YES → 进入 D
│
├── D. 风险合同（仅 G-C1 PASS）
│   ├── D0 条件增益/伤害 estimand 冻结
│   ├── D1 simultaneous one-sided bound / abstention
│   ├── D2 synthetic operating-characteristic study
│   ├── D3 independent contract validator
│   └── G-D1：风险、coverage、功效三项同时 PASS？
│       ├── NO → 返回 C1 fixed baseline
│       └── YES → 进入 E
│
├── E. 新独立 development cohort（不是 locked 108）
│   ├── E0 54-parent outcome-blind registration
│   ├── E1 exact restore + passive stability
│   ├── E2 冻结预测后执行 paired C1/C6 evidence
│   ├── E3 grouped out-of-cohort validation
│   └── G-E1：严格超过 C1、Harm 合格、跨组 Rescue？
│       ├── NO → 停止，不启动 108
│       └── YES → 进入 F
│
└── F. 108-parent locked confirmatory cohort（最后一步）
    ├── F0 三任务 × 18 cells × 2 parents outcome-blind freeze
    ├── F1 frozen predictions / hashes / analysis plan
    ├── F2 formal execution
    ├── F3 independent completion + statistics
    └── F4 唯一论文路线发布并停止
```

## 4. A — 证据重置

### A0–A3 任务

1. 锁定 S4/S5/S6、D0、D1、Idea Spark 三次失败审计及 hashes。
2. 明确：S6 路线按旧 frozen precedence 仍有效，但不能再声称 C2 是全局 strongest fixed。
3. 后续所有方法比较以 C1 为 primary reference；C2 作为历史/frozen-route baseline 保留。
4. `[1,6]=54/54` 只表示 potential-outcome union；禁止称其为 100% selector。
5. 预注册 B 与 C：B 可独立完成；C 的负结果不得用于事后改变 B 的候选或任务。

**输出：** `POST_D1_EVIDENCE_LOCK`  
**运行成本：** simulator=0，provider=0。

## 5. B — 保底主线：跨任务 executable-library audit

### B0 三任务兼容性

对已静态选择的 LIBERO Spatial/Object/Goal 三任务逐一验证：

- runtime object handles；
- observation schema；
- success predicate；
- exact restore；
- passive stability；
- frozen policy identity；
- controller action acceptance；
- contact/support event producers。

不满足 3/3 时，不进入跨任务 formal experiment。

### B1 Executable contract

对每个 formal Candidate 建立：

```text
semantic token → value producer → controller consumer → runtime witness
```

### 3.1 当前执行断点（2026-08-02）

- A0–A3：完成；独立验证通过。
- B0：完成；三个 outcome-blind Position 任务 runtime gate 为 3/3。
- B1/G1：完成；EQCRG V2 在三个任务上均为 declared non-Base K=7、runtime witnessed `K_eff=7`。
- B2 parent gate：完成；6/6 parents 通过 exact restore 与长期 passive stability。
- B2 formal Attempt 1：在 0/144 的 identity preflight 因过期 V2 identity config 停止；无 simulator reset、formal inference、Candidate 或 outcome。Recovery V2 已通过 preparation validator，但没有新的显式执行授权。
- C0 Attempt 1：launcher import failure，未进入 main；Recovery V2 已通过 preparation validator，但没有新的显式执行授权。
- B2 completion、realized quotient、metrics、route validators：已冻结并通过 144-branch synthetic end-to-end regression；不会在不完整 formal evidence 上发布结果。
- 离线 novelty-collision audit：完成。当前可防守假设是 outcome-blind producer-consumer-witness contract + realized behavioral quotient；单独的 recovery/handoff、几何扰动、trace validation 均不构成足够新颖性。
- 现有证据 contract ablation：完成并独立验证 12/12。V1 为 formal K=8、`K_eff=7`、4 个 semantic mismatch、仅 1/3 task 可直接 runtime witness；EQCRG 为每任务 non-Base `7/7` realized classes、21/21 producer-consumer-witness。该结果只证明完整性改善，尚不证明 outcome utility。
- F-N2/F-N3 ablation protocol：已 outcome-blind 冻结并独立验证 13/13。F-N2 比较 matched pre-quotient semantic registry 与 EQCRG quotient registry；F-N3 固定 L0 descriptor→L1 producer→L2 consumer→L3 action quotient→L4 state/contact/event quotient。人为 injected alias 只能验证工具，不能通过创新 gate；自然 alias 必须在至少两个任务出现并改变计数、排序、多重比较或科学 route。

当前不可越过的执行边界：基础设施失败后的 B2/C0 Recovery V2 不属于此前“科学负结果自动续跑”授权；必须取得一次新的显式授权。获得授权后先完成 B2，再完成 C0，并严格按已有 S1→S2→S3 科学负结果路由连续执行。

Selector 数据隔离补充：EQCRG/B2 属于 B 主线，不能在读取 B2 outcome 后追认成 S3 Selector 的 development/confirmation evidence。若 S1、S2 科学失败，S3 必须另行冻结 Generator-V2 selector estimand，并使用不复用 B2 的 fresh outcome-blind pilot（≤144 branches）。B2 只能提供 executability、natural-alias 和跨任务 ranking hypothesis。

同时登记：

- nominal candidate ID；
- exact action-prefix hash；
- realized state/contact/event signatures；
- quotient class；
- unsupported semantic fields。

### B2 小型 falsification pilot

设计：`3 tasks × 2 parents × 8 arms × 3 repeats = 144 branches`。

只回答三个问题：

1. 是否仍出现 formal K > realized K_eff？
2. 未消费的 semantic token 是否跨任务复现？
3. fixed-candidate ranking 是否随任务改变？

**G-B1：** 至少两个任务出现可复现的 contract/quotient mismatch，或 strongest-fixed ranking 显著随任务改变，才值得执行 B3。否则把现有结果限定为单任务工程审计。

### B3 正式跨任务 audit

建议：`3 tasks × 18 registered parents × 8 arms × 3 repeats = 1296 branches`。

注意：这里的 18 parents/task 是跨 18 个 perturbation cells 的一个 parent/cell，不是旧 108 locked cohort。

主要指标：

- nominal K 与 realized K_eff；
- semantic witness rate；
- duplicate ratio；
- candidate ranking stability；
- C1/C2/C6 paired Rescue/Harm；
- task/family/sign worst group；
- repeat stability。

**保底论文成立条件：** mismatch 不是单个 bug，而是在至少两个任务或多个候选语义上系统复现，并实际改变 candidate counting、ranking 或科学结论。否则“contracts/hashes”只能算工程卫生。

## 6. C — 条件创新主线：新增信息可分性

### C0 Frozen-policy signal access audit

先确定 frozen π0.5 在不执行环境动作的情况下能否稳定暴露：

1. observation embedding 或等价 policy feature；
2. 同一 observation 下的多个 action-chunk samples；
3. action-chunk mean/covariance/entropy；
4. overlapping chunks 的 temporal discrepancy；
5. policy log/seed/normalization identity；
6. provider sampling 是否真正随机、是否可复现。

若只能返回单个确定性 action 且没有 embedding，不允许伪造 uncertainty；转而只做 B 主线。

### C1 Existing-54 feature extraction

在已有 54 parent snapshots 上，只进行 frozen observation/provider probes，不 `env.step`，不执行 Candidate。建议特征组：

- `OOD_obs`：相对 frozen success-reference bank 的 observation novelty；
- `ACE`：action-chunk dispersion/entropy；
- `TIDE_like`：重叠动作块的不一致性；
- `Align_c`：候选 C1/C6 静态动作方向与 π0.5 首个 action chunk 的几何一致性；
- `Margin_16 = Align_6 - Align_1`；
- 可选 task-progress signal，但必须冻结模型和 prompt，且不得读取 outcome。

每组信号都要有 producer、consumer、shape、seed、hash 和 availability contract。

### C2 Discordant-only diagnosis

现有有效信息主要来自 10 个 discordant parents（3 Rescue、7 Harm）。先问“信号是否区分方向”，而不是直接宣称 policy improvement：

- exact permutation test；
- AUROC / AUPRC 及 parent bootstrap interval；
- leave-one-discordant-out；
- leave-family-out、leave-sign-out；
- label-permutation negative control；
- episode-permuted signal negative control。

样本极小，任何正结果都只算 hypothesis-generation。

### C3 Selective decision diagnostic

比较：

- C1 fixed；
- D1 best static model；
- policy-internal signal only；
- static + policy-internal；
- C1/C6 Oracle ceiling。

**G-C1（全部满足才 PASS）：**

1. grouped OOF success 严格超过 C1=`51/54`；
2. OOF Harm=0；
3. 至少救回 2/3 C1 misses；
4. Rescue 来自至少两个 perturbation cells；
5. leave-family-out 和 leave-sign-out 均不低于 C1；
6. permutation controls 回到 C1 或更差；
7. 决策覆盖率不是靠几乎永远 abstain 获得。

未通过则永久登记 `POLICY_INTERNAL_SIGNAL_NOT_SUFFICIENT_FOR_C1_C6_SELECTION`，不推导风险合同。

## 6.5 G — Generator 生命周期与泛化冻结

### G0 当前立即冻结什么

当前 Generator V1、Formal K8、Candidate mapping 和全部历史 hashes 继续冻结为历史 evidence authority。这个冻结的目的只是保证 S4/D0/D1 可复核，不表示 V1 已适合泛化，也不表示其八个 formal candidates 都是有效的科学类别。

### G1 当前不能冻结成最终方法的原因

- Candidate 2/7 已证实 realized-equivalent；
- 部分 preclose/hold/lift 语义没有 controller-consumption witness；
- C1 在 D0 中成为 strongest fixed，但旧 S6 没有完整报告所有 fixed baselines；
- 单任务证据不能证明 Generator 在新任务上生成的路径仍语义正确、物理可执行或有互补性。

因此不能把 V1 原样命名为“泛化 Generator”后直接进入 108 parents。

### G2 Generator V2 的 outcome-blind 修复

Generator V2 只能根据 B0/B1 的 contract、runtime 和 passive physical evidence 修复，不得根据 Candidate success/Harm 选择路径。每条输出必须具有：

```text
input schema
→ deterministic generation rule
→ exact action contract
→ controller consumer
→ runtime witness
→ unsupported-input fallback
```

重复的 realized classes 必须合并，或以 quotient class 明确登记；不能通过改名恢复 nominal K。

### G3 Development freeze

在 E 的 54-parent 独立 cohort 注册之前，冻结：

- Generator source/commit/hash；
- Candidate contract version 与 canonical loader；
- candidate-to-realized-class mapping；
- task adapter；
- unsupported task/family 的 `C1` 或 `Abstain` fallback；
- feature extractor；
- Selector architecture；
- risk-contract form；
- seeds 和 execution order。

E 可以用于判断整套 frozen development system 是否值得进入 locked evaluation，但不得利用 E outcome 修改后继续把 E 计为独立验证。如果 E 后发生科学修改，必须新建 E2 cohort。

### G4 Locked freeze 与泛化主张

F 的 108-parent cohort 前还要冻结训练完成后的 weights、thresholds、calibration artifacts、全部 parent predictions 和完整 system hash。泛化主张分级：

1. **cell replication：** 同任务、同 family/cell 的新 parent；
2. **task transfer：** 未参与模型/阈值选择的新 task；
3. **family transfer：** 完全 held-out perturbation family；
4. **suite/embodiment transfer：** 新 simulator 或真实机器人。

只完成第一级不能写“任务泛化”；三个任务都用于 development 时也不能把 leave-task-out 结果等同于真正 locked unseen-task validation。至少保留一个完全不参与 Generator/Selector/threshold 开发的任务，才允许 task-generalization claim。

## 7. D — 风险合同（条件阶段）

只有 G-C1 PASS 才允许。合同形式：

```text
choose C6 iff L_r(x) - λ U_h(x) > 0 and U_h(x) ≤ α;
otherwise choose C1.
```

其中 `L_r` 是 Rescue probability 的同时单侧下界，`U_h` 是 Harm probability 的同时单侧上界。必须明确：

- 置信覆盖仅在交换性/校准分布假设下成立；
- 它不是“零 Harm”保证；
- 选择后 coverage 与 abstention 必须报告；
- 证明或 proposition 必须说明相对 C1 何时具有正的条件期望效用。

D2 先用 synthetic truth tables 和 Monte Carlo 检查：base rate、label noise、shift、calibration size、λ、α、coverage 的 operating characteristics。不能直接在 locked cohort 调阈值。

## 8. E — 新独立 development cohort

即便 C 通过，也不应直接启动 108 locked cohort。先建立新的 54-parent development cohort：

```text
3 tasks × 3 families × 3 severities × 2 signs × 1 parent = 54
```

流程：

1. outcome-blind registration；
2. exact restore/passive stability；
3. 在任何 Candidate outcome 前冻结每个 parent 的 C1/C6/Abstain 决策；
4. 执行 paired C1 与 C6；
5. selector outcome 由预冻结选择映射到对应 branch，不重复执行或择优；
6. 独立 validator 重算全部 paired metrics。

**G-E1：** selector 必须严格超过 C1、relative Harm 不超过冻结上限、至少在两个任务和两个 perturbation families 产生 Rescue，且 Net Rescue interval 不跨越预注册无效区间。

## 9. F — 108-parent locked cohort

仅 G-E1 PASS 后启动：

```text
3 tasks × 3 families × 3 severities × 2 signs × 2 parents = 108
```

Primary baselines：Base、C1、C2、C6、K2 `[1,5]`、proposed selective rule、Oracle@{1,6}；formal K8 仅在论文仍主张完整 library audit 时保留。

Primary statistics：

- parent-level paired success；
- Rescue/Harm/Net Rescue；
- exact McNemar；
- effect-size interval；
- task/family/sign worst group；
- risk-coverage；
- calibration-to-locked drift；
- realized K_eff。

108 parents 对当前 C1 miss rate `3/54≈5.6%` 只会给出约 6 个预期 Rescue opportunities，因此它是边缘规模，不是宽裕规模。若 development cohort 仍显示约 5% miss rate，启动前必须重新做 power analysis；必要时扩大到 162 parents，而不是用 repeats 冒充独立样本。

## 10. 文献定位

- RecoveryChaining 已经学习 how/when/which controller switching；C3G 不能把“选择恢复动作”本身当新意：<https://arxiv.org/abs/2410.13979>
- Sentinel 说明 temporal action consistency 与 task progress 是互补 failure signals：<https://arxiv.org/abs/2410.04640>
- FIPER 使用 observation OOD、action-chunk entropy 和 success-only conformal calibration；这些是可借用 baseline，不是 C3G 新意：<https://arxiv.org/abs/2510.09459>
- Rewind-IL 已覆盖 training-free detection、split conformal 与 semantic respawning；C3G 不应声称这些单项创新：<https://arxiv.org/abs/2604.16683>
- RACER 通过 recovery data 与语言监督训练恢复 actor，代表 learned-recovery 路线：<https://arxiv.org/abs/2409.14674>

C3G 的可辩护差异应收窄为：

> 对 sparse corrective prefixes 建立 executable/realized identity，并用 frozen-policy pre-outcome evidence 估计 alternative intervention 相对 strongest fixed baseline 的增益与伤害；证据不足时保持 fixed baseline。

## 11. 推荐执行顺序与停止规则

立即顺序：

```text
A0-A3
→ B0-B1
→ G0-G2（仅 outcome-blind contract repair）
→ C0
→ B2 与 C1-C3（互不读取对方新 outcome）
→ 先判 G-C1
→ 只有 G-C1 PASS 才做 D
→ 只有 G-D1 PASS 才执行 G3 并做 E
→ 只有 G-E1 PASS 才执行 G4 并做 F/108
```

最高优先级是 C0：成本低，并能快速判断 policy-internal route 是否在当前 provider contract 下可实现。最高科学保底是 B2：它决定 executable-contract/quotient 是否具有跨任务论文价值。

任何阶段失败都不得通过增加模型复杂度、读取 locked outcome 后改阈值、随机 branch split 或扩大 repeats 来“救正结果”。

## 12. 唯一阶段状态

每个大 gate 只允许以下结果之一：

```text
B_CROSS_TASK_AUDIT_JUSTIFIED
B_AUDIT_RESTRICT_TO_SINGLE_TASK_ENGINEERING_RESULT

C_POLICY_INTERNAL_SEPARABILITY_FEASIBLE
C_POLICY_INTERNAL_SIGNAL_NOT_SUFFICIENT_STOP_SELECTOR

D_RISK_CONTRACT_VALIDATED_NEW_DEVELOPMENT_COHORT_AUTHORIZED
D_RISK_CONTRACT_NOT_SUPPORTED_RETURN_TO_C1

E_NEW_COHORT_PASS_LOCKED_108_AUTHORIZED_NOT_RUN
E_NEW_COHORT_FAIL_STOP_108
```

## 13. 自动续行与替代方法

本任务树的 staged execution 已由
`C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md` 授权。科学负结果不再要求暂停等待用户：

```text
S1 frozen-policy internal evidence
→ 若失败：S2 outcome-blind bounded diagnostic probe
→ 若失败：S3 outcome-blind Generator-V2 opportunity redesign
→ 若失败：关闭 Selector，继续 cross-task audit paper 主线
```

每个方法必须使用新版本、fresh output 和新的预注册证据边界；不得在同一 cohort 上无限换模型。S2/S3 的单次最小 falsification pilot 各自不得超过 144 physical branches。科学失败自动续行，基础设施失败仍然硬停止且不自动重试。

详细执行授权、最大 workload、全局禁止和条件状态机以授权文件为准。
