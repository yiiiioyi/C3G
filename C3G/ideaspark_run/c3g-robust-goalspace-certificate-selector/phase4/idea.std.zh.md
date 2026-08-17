# 观测等价物理双生体揭示恢复 Selector 的能力边界

**方法名称：** Observation-Equivalent Twin Audit (OETA)

## 研究动机
恢复系统可能拥有多条短动作路径，但它必须只根据执行前可见的信息选择其中一条。如果两个物理状态给出的可见输入完全相同，却需要不同的路径，那么再大的分类器也无法解决问题，因为它在两个状态上只能作出相同决策。

已有工作通常学习风险估计器、恢复策略或隐空间动力学模型。这些方法改善的是预测，却没有先验证预测器得到的输入是否包含足够信息。OETA（Observation-Equivalent Twin Audit）直接检验这一前提：构造 policy 可见字节完全一致、但隐藏物体摩擦不同的两个 simulator 状态，在两侧执行同一个冻结 K8 候选库，并测量仅依赖 observation 的 Selector 因无法区分双生体而必然损失的价值。

精确 simulator 恢复、冻结 VLA 服务、原子化 branch 证据和 repeat 验证，使这个受控实验现在可以执行。若混叠差距为正，说明当前接口缺少必要的物理信息，不应继续只靠扩大 Selector 容量；若差距为零，则排除隐藏摩擦这一解释，同时仍允许继续检验任务语义或学习式路由，但不能据此声称所有隐藏变量都无关。

## 方法
### M1-TwinConstruction
*构造并验证物理属性不同、但 policy 输入完全一致的 parent pairs。*

1. 建立一个冻结 protocol 文件，逐项列出 Selector 可见字段及其 dtype、shape，并登记 18 个实验 pair（每个 task 6 个）和每个 task 1 个 identical-physics control pair。把每个 task 的 target object 解析到 MuJoCo collision geometry，同时记录 Candidate contract hash、episode seed，以及 0.5 和 1.5 两个摩擦倍数。【作者需决定：若 object 含多个 collision geometries，应选择一个 canonical geometry，还是完整有序 geometry 集合；该选择决定修改一个 scalar 还是多个 object-level scalars。】在打开任何 outcome 前发布 protocol 与 coordinate list 的 hash。
   - _为什么：_ 这一步明确 Selector 可以使用哪些信息，并阻止根据 Candidate 结果挑选双生体。
2. 对每个 coordinate 创建两个 fresh simulator 副本，并恢复完全相同的 position、velocity、controller cache、observable state、timestep 和 random state。复制 canonical MuJoCo friction array，只把登记 target geometry 的 sliding-friction component 0 在一侧改为 $0.5 \mu $、另一侧改为 $1.5 \mu $；torsional friction、rolling friction、mass、geometry 和 state 都不得改变。在不执行 env.step 的情况下刷新 model，并保存 byte hash 和完整字段差异清单。
   - _为什么：_ 两个状态只在一个隐藏接触参数上不同，而运动学状态和预期 policy 输入保持不变。
3. 使用独立 validator 比较 twin 两侧，且不得导入构造代码。检查 position、velocity、controller state、instruction bytes、Candidate contracts、observation 字段顺序、每个 observation array 的 dtype、shape、bytes，以及最终 provider-request payload。只有 Selector 可见输入完全一致，且 model 中唯一差异就是登记的 sliding-friction entry 时，才接纳该 pair。

*双生体身份门要求所有 Selector 可见输入逐字节一致。*
$$ O(s_j^-)=O(s_j^+) \tag{1} $$

   - _为什么：_ 只有两个输入确实不可区分时，Selector 的数学上界才成立。
4. 对 twin 每一侧执行 3 次 fresh restore，随后用 action [0,0,0,0,0,0,-1] 运行 60 个 passive steps。逐 step 保存 object pose、target/support contacts、terminal state、controller-state hash 和 observation hash。分别对两侧应用已经冻结的 drift、contact、terminal 和 repeat-equality 规则，只有全部 6 条 passive trajectories 通过时才保留该 pair。
   - _为什么：_ 这样可以避免把无效或漂移的 parent 错当成 Selector 信息不足的证据。

### M2-SelectorCeiling
*执行 K8，并把成对 outcome 转换为精确的 observation-only 价值上界。*

5. 创建固定 execution list，包含 pair ID、twin side、arm 0–7 和 repeat 0–2，并让匹配 twin sides 使用相同 repeat seed。每个 branch 都恢复登记状态、检查 pre-action identity、执行冻结 intervention 与冻结 handoff policy，并原子保存 action、state、contact、event 和 outcome。基础设施故障立即停止且不 retry，科学失败不得中止。
   - _为什么：_ 完整的成对 K8 表提供计算上界所需的全部反事实价值，不需要训练新模型。
6. 按照冻结 task-success 定义，把每个 repeat-stable branch 转为 binary value。对每个 pair，枚举两个 twins 必须使用同一 arm 时的 8 种选择，再与两个 twins 可分别采用最佳 arm 时的 value 比较，差值就是 $A_{j}$。保留所有并列最佳 arms，汇总 admitted pairs 的 $A_{j}$，并计算预登记的 95% pair-level bootstrap interval。【作者需决定：在 outcome 公开前冻结 percentile 或 bias-corrected and accelerated bootstrap、resample 次数和 random seed。】缺失或不稳定 cell 不得补值。

*当两个不可区分状态必须使用同一候选时，可达到的最佳成对成功率。*
$$ V_{\mathrm{obs},j}=\max_{k\in\{0,\ldots,7\}}\frac{Y_j^{-,k}+Y_j^{+,k}}{2} \tag{2} $$


*完整隐藏状态 Oracle 的价值，以及精确的混叠差距 $A_{j}$。*
$$ V_{\mathrm{full},j}=\frac{\max_k Y_j^{-,k}+\max_k Y_j^{+,k}}{2},\qquad A_j=V_{\mathrm{full},j}-V_{\mathrm{obs},j}\ge 0 \tag{3} $$


*任意仅依赖 observation 的随机 Selector，相对隐藏状态 Oracle 的损失至少为 $A_{j}$。*
$$ V(q\mid O_j)\le V_{\mathrm{obs},j}\;\Longrightarrow\;V_{\mathrm{full},j}-V(q\mid O_j)\ge A_j \tag{4} $$

   - _为什么：_ $V_{obs}$ 是两个 twin 必须采用同一决策时的最佳价值；它与 $V_{full}$ 的差就是精确的信息损失下界。

### M3-ValidityAudit
*通过 identical-physics controls 和独立复算验证科学 route。*

7. 每个 task 选 1 个 control coordinate，创建两侧都保持 canonical $\mu $ 的 twins，但使用独立 branch ID 和匹配 repeat seed。执行相同的 identity、passive、K8 和 bound 计算。两侧 per-arm outcomes 必须完全一致且 $A_{j}=0$；否则 audit instrument 无效，不能解释 hidden-friction 结果。
   - _为什么：_ 该 control 用来排除 simulator 非确定性或重复执行噪声造成的假混叠差距。
8. 建立独立 read-only validator，使用自己的 hash 实现和独立 bound 代码。它必须重建 protocol 与 execution-order hash，验证单字段 model difference 和可见输入完全一致，检查全部 passive/formal coordinates，重算 outcome、ceiling、$A_{j}$、ties、controls、interval 与 route，并确认 training、mutation、旧 branch reuse、automatic retry、Calibration 和 Locked 均为 0。
   - _为什么：_ 独立复算使正负科学结论都可审计，并保持 fail-closed。

