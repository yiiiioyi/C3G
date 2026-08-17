# 给 Codex 的 C3G-Sim 总任务

> 本文件是 Codex 的唯一总任务说明。开始工作前，先阅读本文件、`C3G_SMALL_PAPER_METHOD.md` 和 `C3G_PROGRESS.md`。
> 每完成一个小任务，必须更新 `C3G_PROGRESS.md`。未经用户明确要求，不得偏离本文件的范围。

---

## 1. 总目标

在现有仓库中实现一个**仿真-only、CPU-only 开发、固定候选预算**的 C3G-Sim 实验框架。

系统必须支持：

1. 冻结基础策略产生基础动作块；
2. 第一轮候选生成；
3. 仿真状态保存、恢复和分支执行；
4. C3G-CCD 数据构建；
5. 同状态反事实评价器训练；
6. 纠偏码本构建；
7. 评价器指导的第二轮候选生成；
8. 成功加权的质量—多样性选择；
9. 保守替代基础动作；
10. 完整指标、消融、日志和可复现配置。

---

## 2. 绝对约束

### 2.1 只使用 CPU

所有 Codex 运行的命令必须显式设置：

```bash
export CUDA_VISIBLE_DEVICES=""
export C3G_DEVICE=cpu
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
```

代码启动时必须检查：

- `torch.cuda.is_available()` 不得被当作运行设备；
- 配置中的 device 必须为 `cpu`；
- 禁止调用 `.cuda()`；
- 禁止依赖 CUDA-only wheel；
- 禁止启动 GPU policy server；
- 禁止运行本地 π0.5 大模型推理。

允许的基础策略接口：

- `cached`；
- 用户已经启动的外部 `http` 服务；
- `mock` 单元测试。

Codex 不得自行启动外部服务。

### 2.2 不创建智能体

禁止：

- 创建任何子智能体；
- 使用多智能体框架；
- 使用 agent orchestration；
- 自动递归分解并启动后台代理；
- 调用会自行规划和执行的机器人智能体；
- 启动长期后台任务。

所有工作必须由当前 Codex 会话按任务清单逐项完成。

### 2.3 不做超范围研究

禁止加入：

- 真机；
- 世界模型；
- 数字孪生；
- 在线强化学习；
- π0.5 微调；
- learned Set Transformer；
- 大型 VLM 训练；
- 未经批准的新 benchmark。

### 2.4 不伪造实验

- 未执行的结果必须标记为 `NOT RUN`；
- mock 结果不得进入论文主结果；
- 缺数据时创建接口、fixture 和测试，不得制造“看似真实”的数值；
- 任何失败、缺依赖或阻塞都必须写入进度文件；
- 不得删除不利结果。

### 2.5 不做危险或破坏性操作

- 不使用 `rm -rf`；
- 不覆盖未知文件；
- 不重写用户已有进度记录；
- 不执行无界循环；
- 不使用 `nohup`、`tmux`、`screen` 或后台 `&`；
- 不主动下载大型 checkpoint 或数据集；
- 新依赖必须是 CPU 版本，并记录原因。

---

## 3. 推荐仓库结构

在不破坏原仓库结构的前提下，优先创建：

```text
c3g/
  __init__.py
  config.py
  types.py
  utils/
    cpu_guard.py
    seed.py
    logging.py
    hashing.py
  policy/
    base.py
    cached_provider.py
    http_provider.py
    mock_provider.py
  action/
    adapter.py
    spline.py
    constraints.py
  candidates/
    base.py
    temporal_noise.py
    structured.py
    gripper.py
    codebook.py
    guided.py
    set_selection.py
  data/
    schema.py
    storage.py
    splits.py
    validators.py
    pair_sampling.py
  sim/
    interface.py
    state_restore.py
    branch_collector.py
  critic/
    model.py
    heads.py
    losses.py
    calibration.py
    trainer.py
  eval/
    opportunity.py
    critic_metrics.py
    policy_metrics.py
    ablations.py
  cli.py

configs/
  cpu_debug.yaml
  pilot_collection.yaml
  critic_mvp.yaml
  c3g_full.yaml
  ablations/

scripts/
  check_cpu_only.py
  validate_dataset.py
  fit_codebook.py
  train_critic.py
  run_opportunity_audit.py
  run_online_eval.py
  export_tables.py

tests/
  fixtures/
  test_cpu_guard.py
  test_action_adapter.py
  test_candidate_budget.py
  test_state_restore.py
  test_split_leakage.py
  test_pair_sampling.py
  test_codebook_train_only.py
  test_conservative_gate.py
  test_metrics.py

C3G_PROGRESS.md
C3G_SMALL_PAPER_METHOD.md
```

若仓库已有等价结构，应适配而不是重复创建。

---

## 4. 大任务与小任务

# P0：仓库审计与 CPU 防护

## P0-T1：审计现有仓库

**目标：**

- 找到环境入口、策略接口、动作格式、配置系统、测试框架和已有进度文件。
- 不修改功能代码。

**输出：**

- 在 `C3G_PROGRESS.md` 记录仓库结构摘要；
- 记录可复用模块；
- 记录缺失依赖；
- 记录动作空间与 horizon 的已知信息。

**验收：**

- 不产生功能性改动；
- 进度文件包含审计结论；
- 不猜测未知字段。

## P0-T2：实现 CPU Guard

**目标：**

创建统一设备检查。

**要求：**

- 配置只能选择 `cpu`；
- 检测 `.cuda()` 或显式 CUDA device 的代码路径；
- 提供 `assert_cpu_only()`；
- CLI 启动时调用；
- 测试中模拟 CUDA 可见时仍拒绝使用 GPU。

**验收命令：**

```bash
CUDA_VISIBLE_DEVICES="" C3G_DEVICE=cpu python scripts/check_cpu_only.py
CUDA_VISIBLE_DEVICES="" C3G_DEVICE=cpu python -m pytest tests/test_cpu_guard.py -q
```

## P0-T3：建立配置与可复现基础

**目标：**

统一随机种子、线程数、输出目录和实验 ID。

**验收：**

- 相同 seed 生成完全相同的 mock candidates；
- 实验配置会复制到输出目录；
- 每次运行保存 Git commit/hash 或标记 `unavailable`。

---

# P1：核心数据结构与接口

## P1-T1：定义强类型数据结构

至少包含：

- `ObservationRef`
- `ActionChunk`
- `Candidate`
- `ParentStateRecord`
- `BranchOutcome`
- `CandidateSet`
- `CriticPrediction`
- `ExperimentResult`

**验收：**

- 所有数组形状被验证；
- action horizon 和 action dim 不一致时立即报错；
- before/after safety action 分开保存。

## P1-T2：实现基础策略 Provider

实现：

- `CachedPolicyProvider`
- `HttpPolicyProvider`
- `MockPolicyProvider`

**严格要求：**

- 不实现本地 π0.5 加载；
- HTTP Provider 不负责启动服务；
- Cached Provider 对 observation hash、checkpoint ID 和 normalization ID 做一致性检查。

## P1-T3：实现 ActionAdapter

支持：

- EEF delta；
- joint position；
- gripper channel；
- 单位和范围验证。

**要求：**

- 结构化 EEF 残差不能直接添加到 joint action；
- 没有 IK/Jacobian 时应明确报错或禁用该候选家族；
- 不得静默退化。

---

# P2：候选生成模块

## P2-T1：时间基残差

实现 B-spline 或 RBF basis：

\[
\Delta a=Bc
\]

**验收：**

- 输出与 action chunk 同形；
- 边界平滑；
- 固定 seed 可复现；
- 与直接白噪声 baseline 分开。

## P2-T2：第一轮候选

实现固定 \(K_0=4\)：

1. base；
2. temporal noise；
3. structured pose；
4. gripper timing。

**验收：**

- base 永远为 index 0；
- 候选数严格等于配置；
- 每个候选记录 family 和参数；
- 不合法候选被标记而不是悄悄替换。

## P2-T3：候选安全约束

实现：

- action range；
- velocity；
- joint limit；
- workspace；
- gripper legality；
- 可选 collision precheck。

**验收：**

- 每个过滤原因可统计；
- safety filter 前后动作同时保存。

---

# P3：仿真分支采集与数据集

## P3-T1：仿真接口抽象

定义：

- `save_state()`
- `restore_state()`
- `step_action_chunk()`
- `get_task_progress()`
- `get_terminal_success()`
- `get_failure_signals()`

若现有环境不支持某项，创建适配层并明确标记缺失。

## P3-T2：状态恢复一致性测试

**目标：**

从同一父状态重复执行同一动作，结果必须一致到配置容差。

**验收：**

- 对至少一个 mock 环境通过；
- 真实仿真适配存在时，输出 restore consistency report；
- 不一致时阻塞正式 CCD 采集。

## P3-T3：C3G-CCD Schema 与存储

推荐使用：

- metadata：Parquet；
- 大数组：NPZ/Zarr；
- 图像：引用路径或压缩存储；
- 每个 parent state 可独立读取。

**验收：**

- schema version；
- 原子写入；
- 中断后可恢复；
- 完整性校验；
- 不重复写入相同 parent state。

## P3-T4：Branch Collector

**目标：**

从一个父状态执行 \(M\) 个候选分支。

**要求：**

- 每个分支前恢复同一状态；
- 记录环境 seed 和状态 hash；
- 记录候选执行前缀；
- 记录 terminal 或 short-horizon 标签；
- 未完成 rollout 使用显式 censor 标记。

---

# P4：Opportunity Audit

## P4-T1：实现指标

至少实现：

- Base Success；
- Oracle@K；
- Opportunity@K；
- 成功候选数量；
- duplicate ratio；
- family-wise success；
- safety rejection rate。

## P4-T2：运行 CPU Smoke Audit

只允许使用：

- mock 环境；
- 小 fixture；
- 缓存数据子集。

不得把 smoke 数值写成论文结果。

## P4-T3：生成 Pilot 报告

如果真实缓存数据存在，运行 pilot；否则生成命令、配置和 `BLOCKED` 记录。

**Go/No-Go：**

- Oracle@8 − Base < 8pp：暂停 critic 扩展；
- Structured Oracle@8 − SDE Oracle@8 < 3pp：优先改生成器；
- 指标脚本必须在 synthetic case 上通过手算对照。

---

# P5：反事实评价器 MVP

## P5-T1：同父状态 Pair Sampler

实现：

- success/failure pair；
- hard pair；
- tie filtering；
- family-balanced sampling；
- parent-grouped batch。

禁止跨父状态构造主要 ranking 标签。

## P5-T2：CPU 友好 Critic

实现：

- context projection；
- action temporal encoder；
- shared trunk；
- 3 bootstrap utility heads；
- success head。

默认模型参数量保持小型，并记录参数量。

## P5-T3：损失与训练器

先实现：

- Bradley–Terry；
- success BCE；
- Brier/calibration；
- bootstrap masks。

**要求：**

- CPU dataloader；
- 可中断恢复；
- 保存 best-by-validation checkpoint；
- early stopping；
- 所有超参数来自配置。

## P5-T4：离线评价

输出：

- hard-pair accuracy；
- AUC；
- Brier；
- ECE；
- parent-level bootstrap CI；
- 按任务和候选家族分组结果。

---

# P6：纠偏码本与多任务评价头

## P6-T1：纠偏残差提取

从同父状态的失败候选和成功候选构造残差。

**要求：**

- 只使用训练 split；
- 使用物理后果特征；
- 记录每个失败候选拥有多少成功纠偏；
- 没有成功纠偏的样本不伪造标签。

## P6-T2：拟合码本

实现 K-Means/MiniBatchKMeans。

**验收：**

- codebook metadata 包含 train split hash；
- 测试集不得参与拟合；
- 输出每个 mode 的支持数和物理解释摘要；
- 单一 mode 占比异常时报警。

## P6-T3：增加评价头

增加：

- failure type；
- correction mode；
- mode residual；
- outcome vector。

## P6-T4：模式坍缩检查

报告：

- mode usage entropy；
- 最大模式占比；
- mode confusion；
- 每个 mode 的真实 success correction rate；
- mode 间输出距离。

---

# P7：评价器指导的第二轮候选

## P7-T1：多模式槽位分配

固定 \(K_1=4\)。

要求：

- 优先选择不同模式；
- 模式不足时使用确定的补足规则；
- 所有选择可追溯；
- 不允许重复生成同一参数候选。

## P7-T2：Trust Region 与合法性

实现：

- normalized residual norm；
- per-dimension bound；
- action adapter check；
- safety constraints。

## P7-T3：后果空间相似度

使用 critic outcome head 输出构造相似度。

必须区分：

- action-space distance；
- outcome-space distance；
- success-weighted outcome diversity。

## P7-T4：贪心集合选择

实现固定预算的质量—多样性选择。

**验收：**

- 低成功权重候选不会仅凭差异大被优先选择；
- deterministic test 可手算；
- 输出每次选择的质量项、多样性项和 trust penalty。

---

# P8：保守选择与完整指标

## P8-T1：相对优势门控

实现：

\[
E[\Delta]-\beta Std[\Delta]>\delta
\]

否则回退 base。

## P8-T2：策略指标

实现：

- Selected Success；
- Rescue；
- Harm；
- Conditional Selection；
- Oracle gap utilization；
- replace/fallback rate；
- per-family selection rate。

## P8-T3：统计不确定性

至少实现：

- episode bootstrap CI；
- parent-state bootstrap CI；
- per-task aggregate；
- macro average；
- 不使用仅候选级独立假设的错误置信区间。

---

# P9：实验矩阵与消融

## P9-T1：等预算 Baseline

配置以下实验：

1. base；
2. random among K；
3. SDE + random；
4. SDE + scalar critic；
5. structured + scalar critic；
6. top-1 correction；
7. top-4 correction；
8. top-4 + action diversity；
9. full C3G；
10. oracle。

自动检查：

- 相同 K；
- 相同 horizon；
- 相同执行前缀；
- 相同 episode seeds；
- 相同任务集合。

## P9-T2：数据监督消融

配置：

- expert-distance proxy；
- noise-level proxy；
- cross-state absolute；
- same-state factual outcome；
- factual + hard pairs。

如果某 baseline 无法实现，不得用不等价替代；记录 `BLOCKED` 和原因。

## P9-T3：表示消融

配置：

- raw action residual；
- spline residual；
- action-space clustering；
- outcome-space clustering。

---

# P10：在线仿真评估与论文导出

## P10-T1：在线评估 Runner

要求：

- final config immutable copy；
- 模型 checkpoint hash；
- 数据/任务版本；
- 每 episode 独立日志；
- 中断后可恢复；
- 不重复计算已完成 seed。

## P10-T2：结果验证

自动检查：

- mock/debug feature 未进入 final；
- 所有 final 任务已冻结；
- 所有阈值来自 validation；
- 不存在 split leakage；
- 候选预算一致；
- 论文表格数值能回溯到原始 episode 日志。

## P10-T3：导出表格和图

生成：

- CSV；
- Markdown tables；
- LaTeX tables；
- Oracle@K 曲线数据；
- Opportunity/Rescue/Harm 分解；
- calibration 数据；
- mode visualization metadata。

不需要生成复杂论文排版。

---

## 5. Codex 每个小任务的工作协议

每次只处理一个小任务，并严格执行：

1. 阅读 `C3G_PROGRESS.md`；
2. 确认当前任务 ID；
3. 检查是否有前置依赖；
4. 做最小必要改动；
5. 运行 CPU-only 测试；
6. 检查 Git diff；
7. 更新 `C3G_PROGRESS.md`；
8. 再进入下一个未阻塞任务。

每个进度记录必须包含：

```text
Date/Time:
Task ID:
Status:
Goal:
Files changed:
Commands run:
Test results:
Artifacts:
Decisions:
Known limitations:
Blockers:
Next task:
```

---

## 6. 统一验收命令

根据仓库实际入口调整，但必须保持 CPU-only：

```bash
export CUDA_VISIBLE_DEVICES=""
export C3G_DEVICE=cpu
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4

python scripts/check_cpu_only.py
python -m pytest -q
python scripts/validate_dataset.py --config configs/cpu_debug.yaml
python scripts/run_opportunity_audit.py --config configs/cpu_debug.yaml
```

正式训练和评估只有在真实缓存数据存在时才允许运行。否则：

- 完成代码；
- 完成单元测试；
- 生成配置；
- 在进度文件中标记 `BLOCKED: missing real cached data`。

---

## 7. 关键停止条件

出现以下任一情况时，不得继续堆模型：

1. 状态恢复不一致；
2. action space 未确认；
3. 基础动作与真实执行动作不一致；
4. Oracle@8 无明显 gap；
5. structured candidates 不优于等预算 SDE；
6. critic 只在随机 split 上好、按 parent split 崩溃；
7. 二轮生成只提高 critic score，不提高真实 simulator outcome；
8. Harm 超出阈值；
9. final 结果使用 debug/privileged feature；
10. 任何数据泄漏检查失败。

发生停止条件时：

- 更新 `C3G_PROGRESS.md`；
- 保存最小复现实验；
- 给出根因假设；
- 不擅自扩大模型或候选数量。

---

## 8. 完成定义

项目完成必须同时满足：

- CPU-only guard 通过；
- 单元测试通过；
- 数据 schema 和 leakage validator 完整；
- Opportunity Audit 可复现；
- Critic MVP 可训练和评价；
- Codebook 只用 train split；
- 二轮候选固定预算；
- 保守门控工作；
- 等预算 baseline 齐全；
- 指标可回溯；
- `C3G_PROGRESS.md` 完整记录所有执行过程；
- 未运行的实验明确标记；
- 没有创建任何智能体或后台任务。
