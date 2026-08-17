# C3G-Sim 小论文完整方法

## 0. 项目定位

**项目名：** C3G-Sim
**英文题目：** *C3G-Sim: Counterfactual Critic-Guided Candidate Generation for Budgeted Test-Time Scaling of Robot Policies*
**中文题目：** *面向固定推理预算的反事实评价器引导候选轨迹生成*

### 0.1 本论文只做什么

本论文只研究仿真环境中的以下问题：

> 在冻结基础策略、候选数量固定为 \(K\) 的条件下，能否利用同一状态下多个候选动作的真实仿真后果，训练一个同时进行排序、失败诊断和纠偏模式预测的评价专家，并让该评价专家生成第二轮互补候选，从而同时提高候选覆盖率和最终选择成功率？

### 0.2 本论文明确不做什么

本版本不包含：

- 真机实验；
- 数字孪生或视频世界模型；
- 在线强化学习；
- 重新训练或微调 π0.5；
- 大型端到端 Set Transformer；
- 不固定候选数量的暴力采样；
- 依赖未执行候选伪标签的训练；
- 任何多智能体、自动智能体或子智能体系统。

### 0.3 论文的最小可发表故事

论文只保留三个紧密连接的贡献：

1. **反事实候选数据：** 在同一仿真父状态中执行多个候选动作，使用真实后果而不是专家距离或噪声大小构造监督。
2. **纠偏型评价专家：** 评价器同时预测相对价值、失败类型、纠偏模式及不确定性，而不是只输出一个分数。
3. **固定预算二轮生成：** 评价器根据第一轮候选暴露的问题，分配第二轮纠偏槽位，并在高质量候选内部维持后果多样性。

---

## 1. 研究问题与假设

### 1.1 研究问题

现有候选轨迹方法常采用“先盲目采样、后排序”的单向流水线。该结构存在两个问题：

- 评价器无法补充候选集中不存在的成功动作；
- 独立噪声采样产生的候选可能高度重复，或者只增加无意义的动作距离。

C3G-Sim 将问题改写为：

\[
\text{Critic}:
(o_t,l,a_i)
\rightarrow
\{\text{value},\text{failure},\text{correction},\text{uncertainty}\}
\]

\[
\text{Generator}:
(o_t,l,\mathcal C_0,\text{critic outputs})
\rightarrow
\mathcal C_1
\]

最终候选集为：

\[
\mathcal C = \mathcal C_0 \cup \mathcal C_1,\quad |\mathcal C|=K
\]

### 1.2 可检验假设

- **H1：生成侧假设。** 结构化纠偏候选的 Oracle@K 高于等预算的独立 SDE/高斯候选。
- **H2：评价侧假设。** 同状态真实后果监督训练的评价器，比专家距离、噪声大小或跨状态绝对分数更能选择成功动作。
- **H3：闭环假设。** 评价器指导的第二轮纠偏生成，在固定 \(K\) 下同时提高 Oracle@K 和 Selected Success。
- **H4：安全假设。** 采用相对优势置信下界后，完整方法不会通过大量破坏基础策略原本正确的动作来换取 Rescue。

---

## 2. 整体方法

```text
观测 o_t + 语言 l + 机器人状态 q_t
                    │
                    ▼
              冻结基础策略
                    │
                    ▼
           基础动作块 a_base
                    │
                    ▼
第一轮候选 C0（基础 + 低噪声 + 结构化 + 夹爪时序）
                    │
                    ▼
反事实评价专家 Fθ
  ├─ 相对价值与成功概率
  ├─ 失败类型
  ├─ 纠偏模式分布
  ├─ 连续纠偏幅度
  ├─ 后果嵌入
  └─ Bootstrap 不确定性
                    │
                    ▼
第二轮候选 C1（按纠偏模式分配固定槽位）
                    │
                    ▼
成功加权的质量—多样性选择
                    │
                    ▼
相对优势置信下界门控
                    │
                    ▼
执行最佳候选或回退到基础动作
```

推荐默认预算：

\[
K=8,\quad K_0=4,\quad K_1=4
\]

所有主 baseline 必须使用相同的 \(K\)。

---

## 3. 基础策略接口

### 3.1 基础策略保持冻结

基础策略只负责输出动作块：

\[
a_{\text{base}}\in \mathbb R^{H\times D}
\]

C3G 不更新其参数。

### 3.2 CPU-only 开发约束

Codex 不在本地加载 π0.5，不启动 GPU，不训练基础策略。代码必须支持三种策略提供方式：

1. **cached：** 从磁盘读取已经保存的基础动作或上下文特征，默认方式；
2. **http：** 调用由用户单独管理的外部策略服务，Codex 只能调用，不能创建或启动该服务；
3. **mock：** 单元测试使用的确定性小策略。

最终论文结果必须使用 `cached_pi05` 或外部 π0.5 服务产生的数据。`mock` 和 `sim_state_debug` 只能用于代码验证，不能进入最终表格。

---

## 4. 第一轮候选生成

第一轮固定生成四类候选：

\[
\mathcal C_0=
\{
a_{\text{base}},
a_{\text{noise}},
a_{\text{pose}},
a_{\text{gripper}}
\}
\]

### 4.1 基础候选

\[
a_0=a_{\text{base}}
\]

基础候选永远保留，任何方法不得删除。

### 4.2 时间相关低噪声候选

不使用每个时间步独立白噪声，而使用时间平滑残差：

\[
\Delta a=Bc
\]

其中 \(B\in \mathbb R^{H\times P}\) 为 B-spline 或 RBF 时间基，\(c\) 为低维控制点。候选为：

\[
a_{\text{noise}}=a_{\text{base}}+\sigma Bc
\]

该候选作为 SDE/随机多样性 baseline 的轻量近似。

### 4.3 结构化位姿候选

纠偏模式包括：

- \(+x,-x,+y,-y,+z,-z\)；
- \(+\text{roll},-\text{roll}\)；
- \(+\text{pitch},-\text{pitch}\)；
- \(+\text{yaw},-\text{yaw}\)；
- 动作幅度缩放；
- 回撤后重新接近。

如果动作空间是 EEF delta，可直接施加位姿残差。
如果动作空间是 joint position，必须通过显式 `ActionAdapter` 使用 Jacobian 或逆运动学映射，禁止把 EEF 残差直接加到关节动作。

### 4.4 夹爪时序候选

对夹爪通道执行：

- 提前闭合；
- 延迟闭合；
- 提前释放；
- 延迟释放。

第一轮只选择其中一个预定义的任务无关候选，避免扩大预算。

---

## 5. 反事实候选数据集 C3G-CCD

### 5.1 核心定义

在父状态 \(x_t\) 保存完整仿真状态，然后生成候选：

\[
a_t^1,\ldots,a_t^M
\]

依次恢复同一父状态并执行每个候选，得到：

\[
y_t^i=
\{
s_i,r_i,p_i,f_i,e_i
\}
\]

其中：

- \(s_i\)：终局成功；
- \(r_i\)：标准化任务进度；
- \(p_i\)：安全与接触事件；
- \(f_i\)：失败类型；
- \(e_i\)：后果向量或后果嵌入。

### 5.2 每条样本必须保存的字段

```text
parent_state_id
task_id
scene_id
episode_seed
decision_step
instruction
observation_refs
proprioception
action_space
base_action_chunk
candidate_action_chunk
candidate_family
candidate_parameters
executed_prefix_length
sim_state_hash
terminal_success
progress_before
progress_after
object_pose_error
eef_pose_error
contact_state
collision
drop_or_slip
gripper_event
failure_type
recoverable
rollout_length
policy_checkpoint_id
normalization_id
collector_version
```

### 5.3 数据划分

严格按 `parent_state_id` 分组切分：

- 训练：70%
- 验证：15%
- 测试：15%

同一父状态的所有候选必须位于同一个 split。

额外设置：

- seen-task test；
- unseen-task test；
- unseen-perturbation test。

纠偏码本、标准化统计量和阈值只能使用训练集拟合。

### 5.4 标签优先级

候选偏好采用分层规则：

1. 终局成功优先；
2. 成功状态相同时，安全候选优先；
3. 再比较阶段完成度和进度；
4. 差异低于容差的候选视为平局，不用于强 pairwise 标签。

禁止把“动作距离专家更近”作为主要真值。

---

## 6. 纠偏码本

### 6.1 构造纠偏残差

对同一父状态中的失败候选 \(a_i^-\)，寻找成功或明显更优的候选 \(a_j^+\)：

\[
\Delta a_{ij}=\phi(a_j^+)-\phi(a_i^-)
\]

\(\phi\) 将动作块投影到 B-spline 控制点空间。

### 6.2 聚类空间

不在原始动作 L2 空间聚类。聚类特征应包含：

- B-spline 控制点；
- 末端最终 SE(3) 偏移；
- 夹爪事件时间；
- 预测或真实物体位移；
- 接触事件；
- 失败类型。

### 6.3 码本大小

默认：

\[
M_{\text{code}}=8
\]

可消融：

\[
M_{\text{code}}\in\{4,8,12\}
\]

使用 K-Means 或 MiniBatchKMeans，且只在训练 split 上拟合。

### 6.4 模式坍缩防御

第一版不使用纯 MDN，而使用：

\[
p_\theta(z\mid o,l,a)
\]

和：

\[
\Delta a=B(c_z+\delta c)
\]

即“离散模式分类 + 模式内连续残差”。

---

## 7. 反事实评价专家

### 7.1 输入

- 缓存的视觉语言上下文特征 \(h_o\)；
- 机器人状态 \(q_t\)；
- 候选动作块 \(a_i\)；
- 候选家族标签；
- 可选任务阶段特征。

### 7.2 CPU 友好结构

推荐结构：

- 动作编码器：2 层 Temporal Conv1D 或 2 层小型 Transformer；
- 隐藏维度：128；
- 上下文投影：两层 MLP；
- 融合：拼接后 MLP；
- 三个共享主干的 bootstrap 价值头；
- 失败、纠偏模式、后果预测使用共享辅助头。

禁止在本项目中训练大型 VLM。

### 7.3 输出

\[
F_\theta(o,l,q,a_i)=
\{
u_i^{(1:3)},
p_i^{succ},
p_i^{failure},
p_i^{mode},
\delta c_i,
\hat e_i
\}
\]

其中：

- \(u_i^{(1:3)}\)：三个 bootstrap 相对效用；
- \(p_i^{succ}\)：成功概率；
- \(p_i^{failure}\)：失败类型；
- \(p_i^{mode}\)：纠偏模式；
- \(\delta c_i\)：模式内残差；
- \(\hat e_i\)：后果向量。

不确定性：

\[
U_i=\operatorname{Std}(u_i^{(1)},u_i^{(2)},u_i^{(3)})
\]

### 7.4 损失函数

\[
\mathcal L=
\lambda_{rank}\mathcal L_{BT}
+\lambda_{succ}\mathcal L_{BCE}
+\lambda_f\mathcal L_{CE}
+\lambda_m\mathcal L_{mode}
+\lambda_c\mathcal L_{Huber}
+\lambda_e\mathcal L_{outcome}
+\lambda_{cal}\mathcal L_{Brier}
\]

其中 Bradley–Terry 排序只使用同一父状态内的候选对。

### 7.5 Hard-pair 采样

重点采样：

- 动作距离近但真实结果不同；
- 进度接近但安全结果不同；
- 同一候选家族内的成功—失败对；
- 基础动作和最佳替代动作之间的对。

---

## 8. 评价器指导的第二轮生成

### 8.1 锚点候选

第一轮候选中计算：

\[
LCB_i=\bar u_i-\beta U_i
\]

选择：

\[
a_{\text{anchor}}=\arg\max_i LCB_i
\]

但基础动作仍保留到最终选择阶段。

### 8.2 纠偏槽位分配

选择评价器预测的四个不同纠偏模式：

\[
z_1,z_2,z_3,z_4
\]

每个模式生成一个候选：

\[
a'_m=
a_{\text{anchor}}+
B(c_{z_m}+\delta c_m)
\]

如果有效模式少于四个，剩余槽位按以下优先级补足：

1. 相反方向模式；
2. 更小幅度模式；
3. 回撤—重新接近；
4. 低噪声局部探索。

### 8.3 Trust Region

每个候选必须满足：

\[
\|\Delta a\|_{\text{normalized}}\leq \epsilon
\]

并经过：

- 关节限制；
- 速度限制；
- 工作空间限制；
- 碰撞预检查；
- 夹爪动作合法性检查。

不合法候选不得进入评价。

---

## 9. 成功加权的集合多样性

只在具有一定成功可能性的候选之间奖励多样性。

定义：

\[
w_i=
\sigma\left(
\frac{LCB_i-\tau}{T}
\right)
\]

候选相似度在后果空间计算：

\[
K_{ij}=
\exp
\left(
-\frac{\|\hat e_i-\hat e_j\|^2}{2\sigma_e^2}
\right)
\]

集合目标：

\[
J(\mathcal S)=
\sum_{i\in\mathcal S}LCB_i
+
\lambda
\log\det
\left(
I+
W_{\mathcal S}^{1/2}
K_{\mathcal S}
W_{\mathcal S}^{1/2}
\right)
-
\mu D_{\text{trust}}
\]

第一版使用贪心选择，不训练 Set Transformer。

低质量碰撞候选即使差异很大，也因 \(w_i\) 很低而不会得到多样性奖励。

---

## 10. 保守最终选择

直接比较候选相对于基础动作的优势：

\[
\Delta_i=
u(o,a_i)-u(o,a_{\text{base}})
\]

执行替代候选的条件：

\[
\mathbb E[\Delta_i]
-
\beta\operatorname{Std}(\Delta_i)
>\delta
\]

否则执行基础动作。

这一步必须报告：

- 替代率；
- 回退率；
- Rescue；
- Harm。

---

## 11. 实验环境与任务选择

### 11.1 环境

- 标准 LIBERO：仅用于复现和代码验证；
- LIBERO-Plus 或等价扰动设置：主实验；
- 仿真必须支持状态保存与恢复。

### 11.2 任务筛选规则

开发集任务满足：

- 基础成功率位于 30%–80%；
- 任务失败与局部几何、接触、初始状态或动作时序相关；
- 不以纯语言误解作为主要失败原因。

任务筛选只依据基础策略结果，不依据 C3G 完整结果。
一旦最终任务集合冻结，不得根据 C3G 表现删除任务。

### 11.3 推荐规模

Pilot：

- 3 个任务；
- 每任务 200–400 个父状态；
- 每状态 16 个候选。

主数据：

- 6 个训练/验证任务；
- 2 个未见任务；
- 每状态 16 个候选；
- 总分支样本目标 50k–100k。

这些是配置目标，不是硬性领域标准。

---

## 12. 实验分阶段路线

### 阶段 A：基础复现

目标：

- 验证环境、动作空间、归一化和 action horizon；
- 得到可信的基础成功率。

禁止进入后续阶段的情况：

- 基础结果与参考实现差距过大；
- 动作单位、控制频率或相机同步未验证；
- safety filter 修改后的真实执行动作未被记录。

### 阶段 B：Opportunity Audit

比较：

1. Base；
2. 重复 ODE/重复基础候选；
3. 独立高斯或 SDE 候选；
4. 结构化候选；
5. 纠偏码本候选。

计算：

\[
Oracle@K,\quad K\in\{1,2,4,8,16\}
\]

继续条件：

\[
Oracle@8-Base\geq 8\text{ 个百分点}
\]

生成创新继续条件：

\[
Oracle@8_{\text{structured}}
-
Oracle@8_{\text{SDE}}
\geq 3\text{ 个百分点}
\]

若不满足，停止训练复杂评价器，先调整候选生成或任务设置。

### 阶段 C：评价器 MVP

先只训练：

- pairwise ranking；
- success head；
- bootstrap uncertainty。

继续条件：

- 同状态 hard-pair accuracy ≥ 70%；
- ECE ≤ 0.12；
- 选择结果利用至少 35% 的 Oracle gap；
- Harm 不高于 Base 的 3 个百分点。

### 阶段 D：纠偏模式

加入：

- failure head；
- correction mode；
- B-spline residual。

继续条件：

- 模式使用分布没有单一模式占比超过 70%；
- mode-conditioned 候选 Oracle@8 高于固定结构化候选；
- 直接预测原始动作与控制点预测完成消融。

### 阶段 E：完整二轮生成

固定 \(K=8\)，比较：

- 8 个独立 SDE；
- 4 个第一轮 + 4 个随机第二轮；
- 4 个第一轮 + 4 个单方向纠偏；
- 4 个第一轮 + 4 个多模式纠偏；
- 完整 C3G + 成功加权多样性 + 保守门控。

继续条件：

- 完整方法真实仿真成功率高于最强等预算 baseline；
- Oracle@8 和 Selected Success 同时提高；
- 提升不能仅来自替代率大幅上升；
- Harm 不超过预注册阈值。

---

## 13. 主指标

### 13.1 生成指标

\[
Opportunity@K=
P(\exists i:y_i=1\mid y_{\text{base}}=0)
\]

\[
Oracle@K=
P(\exists i:y_i=1)
\]

还需报告：

- 成功候选平均数量；
- 重复候选比例；
- 有效纠偏模式数量；
- 后果空间覆盖；
- 候选安全过滤率。

### 13.2 评价指标

\[
ConditionalSelection=
P(y_{\text{selected}}=1
\mid
y_{\text{base}}=0,\exists i:y_i=1)
\]

\[
\eta=
\frac{
S_{\text{selected}}-S_{\text{base}}
}{
S_{\text{oracle@K}}-S_{\text{base}}
}
\]

还需报告：

- hard-pair accuracy；
- ROC-AUC；
- Brier score；
- ECE；
- risk–coverage curve；
- 各失败类型准确率。

### 13.3 策略指标

\[
Rescue=
P(y_{\text{selected}}=1\mid y_{\text{base}}=0)
\]

\[
Harm=
P(y_{\text{selected}}=0\mid y_{\text{base}}=1)
\]

还需报告：

- Success Rate；
- 替代率；
- 回退率；
- 每次决策 CPU 延迟；
- 候选生成和评价的分项耗时。

---

## 14. 必做 Baseline

1. Base policy；
2. Random choice among \(K\) candidates；
3. SDE/Gaussian + random；
4. SDE/Gaussian + scalar critic；
5. Structured candidates + scalar critic；
6. Single-direction correction；
7. Multi-mode correction without set diversity；
8. Multi-mode correction + ordinary action-space diversity；
9. Full C3G with success-weighted outcome diversity；
10. Oracle selection。

所有 baseline 固定相同候选数量、相同 action horizon 和相同执行前缀。

---

## 15. 必做消融

### 15.1 数据监督消融

- 专家动作距离；
- 候选噪声大小；
- 跨状态绝对分数；
- 同状态真实后果；
- 同状态真实后果 + hard-pair sampling。

### 15.2 评价器消融

- scalar value；
- value + pairwise；
- value + uncertainty；
- value + failure；
- value + single correction；
- value + multi-mode correction；
- full critic。

### 15.3 生成器消融

- 独立白噪声；
- 时间平滑噪声；
- 固定结构化模式；
- critic top-1 mode；
- critic top-4 modes；
- top-4 + 普通多样性；
- top-4 + 成功加权后果多样性。

### 15.4 表示消融

- 直接预测 \(H\times D\) 原始残差；
- B-spline/RBF 控制点；
- 原始动作空间聚类；
- 物理后果空间聚类。

---

## 16. 数据泄漏与低级错误防护

必须自动检查：

1. 同一 `parent_state_id` 不跨 split；
2. 码本只用训练 split 拟合；
3. 归一化统计只用训练 split；
4. 最终测试任务不参与阈值选择；
5. 候选预算一致；
6. 基础动作永远在候选集中；
7. 评价的动作与实际执行动作一致；
8. 执行前缀长度与标签窗口一致；
9. safety filter 前后动作均保存；
10. EEF 与 joint action 不混用；
11. 米/毫米、角度/弧度统一；
12. 旋转误差使用几何距离；
13. 未执行或未完成 rollout 的候选不伪装成失败；
14. 失败 episode 的所有动作不被统一标成坏动作；
15. 调参集和最终测试集完全隔离。

---

## 17. 论文结果表格规划

### 表 1：Opportunity Audit

| Method | K | Base SR | Oracle@K | Opportunity@K | Successful Candidates |
|---|---:|---:|---:|---:|---:|

### 表 2：评价器离线结果

| Critic | Hard Pair Acc | AUC | Brier | ECE | Gap Utilization |
|---|---:|---:|---:|---:|---:|

### 表 3：完整在线仿真结果

| Method | SR | Rescue | Harm | Replace Rate | CPU Latency |
|---|---:|---:|---:|---:|---:|

### 表 4：生成与评价双消融

| Candidate Generator | Critic | Oracle@8 | Selected SR | Harm |
|---|---|---:|---:|---:|

### 图 1

Oracle@K 曲线，\(K=1,2,4,8,16\)。

### 图 2

Opportunity、Conditional Selection 和 Harm 的分解图。

### 图 3

纠偏模式可视化：同一失败动作对应多种成功修正。

### 图 4

风险—覆盖曲线与相对优势门控曲线。

---

## 18. 论文声称边界

只有在真实执行过的仿真结果上允许声称：

- 候选覆盖提高；
- 评价器选择更准确；
- 二轮生成有效；
- 固定预算下成功率提高。

不允许仅依据：

- critic 预测分数；
- 世界模型输出；
- 动作距离；
- 单次成功可视化；
- mock 环境；
- privileged simulator-state 特征；

得出最终论文结论。

---

## 19. 最终最小版本

当资源有限时，论文至少完成：

1. 3–6 个中等难度仿真任务；
2. Base、SDE、结构化候选的 Oracle@K；
3. 同状态反事实评价器；
4. 固定纠偏码本；
5. 二轮多模式候选；
6. 保守选择；
7. 生成—评价 2×2 消融；
8. Seen/Unseen 扰动结果；
9. 完整 Rescue/Harm/Opportunity 分解。
