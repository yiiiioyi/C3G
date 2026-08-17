# MoE-DP: An MoE-Enhanced Diffusion Policy for Robust Long-Horizon Robotic Manipulation with Skill Decomposition and Failure Recovery

paper_id: semanticscholar:256d0ee85480fbece495fa5b67501b7c9eb3ef57
tier: T2
source_used: html_arxiv
warning: none

## Intro

Learning visuomotor policies for robotic manipulation has become a prevailing paradigm, with recent approaches increasingly leveraging powerful generative models, such as diffusion frameworks
[
5
,
2
,
23
,
39
]
, to map high-dimensional observations to control actions. While these methods have demonstrated significant success in short-term tasks, they reveal a critical limitation in long-term, multi-stage scenarios: a lack of stage-awareness. When an intermediate subtask fails—for instance, an unsuccessful grasp—the policy often proceeds with the subsequent action sequence as if the failure never occurred, leading to cascading task failure. This brittleness stems from the underlying structure of the policy’s learned representation, which is typically a high-dimensional and highly entangled ‘black box.’ This opacity not only prevents the policy from recovering from local errors but also fundamentally hinders our ability to interpret how observational features map to actions, making it difficult to analyze, debug, or extend the learned behavior.
A promising architectural paradigm to address these challenges is the Mixture of Experts (MoE) framework
[
17
,
31
,
3
]
, which has seen widespread success in scaling large language models
[
6
,
9
,
27
,
42
,
26
]
and is now gaining traction within robotics
[
16
,
4
,
13
,
29
,
20
]
. The core principle of MoE is to decompose a complex problem into a set of simpler ones by routing inputs to specialized sub-networks, or ‘experts.’ This principle of modular decomposition offers a direct remedy to the limitations of conventional policies. By leveraging MoE, a single, entangled control policy can be broken down into a collection of distinct, interpretable skills, providing a clear path toward enhancing both robustness and interpretability.
In this work, we introduce the Mixture of Experts-Enhanced Diffusion Policy (MoE-DP), which integrates an MoE layer between the visual encoder and the diffusion model. MoE-DP decomposes long-horizon tasks into a set of specialized skills in an end-to-end manner. This approach enhances robustness when facing disturbance and improves interpretability by creating a clear mapping between experts and skills. Our experiments confirm that MoE-DP not only improves success rates under disturbance but also enables flexible inference-time control over learned skills.
Our contributions are threefold:
•
We propose MoE-DP, a novel method that demonstrates strong robustness to environmental disturbances. Evaluated across a suite of 6 long-horizon simulation tasks, MoE-DP achieves a 36% average relative improvement in success rate under disturbed conditions where baseline methods typically fail.
•
Through visualization, we demonstrate that MoE-DP achieves a meaningful and interpretable skill decomposition, where distinct experts are consistently activated for different semantic phases of a task (e.g., approaching, grasping, placing).
•
We demonstrate that this learned decomposition enables inference-time control over the policy’s behavior, allowing us to rearranged subtasks and generalize to new task structures without any re-training.

## Method

To learn a more structured and human-interpretable representation, we introduce an MoE layer to dynamically process the latent features obtained from the observation encoder. This strategic integration transforms the policy’s conditioning from a static feature vector into a dynamic, structured representation. This learned decomposition is the key to enabling two critical capabilities: robust recovery from intermediate task failures and flexible, high-level control over the policy’s behavior at inference time.
III-A
Preliminaries
III-A
1
Visuomotor Diffusion Policy
A diffusion policy models the visuomotor mapping
p
​
(
A
t
|
O
t
)
p(A_{t}|O_{t})
as a conditional denoising process
[
12
,
36
,
30
]
. An encoder first processes a history of observations into a latent vector
𝐳
t
=
Encoder
​
(
O
t
−
T
o
+
1
:
t
)
\mathbf{z}_{t}=\text{Encoder}(O_{t-T_{o}+1:t})
. The policy then generates an action sequence by iteratively refining Gaussian noise over multiple steps using a learned denoising network
ϵ
θ
​
(
A
t
k
,
𝐳
t
,
k
)
\epsilon_{\theta}(A^{k}_{t},\mathbf{z}_{t},k)
. The training objective is a mean-squared error loss to predict the noise added to ground-truth actions:
ℒ
diff
=
𝔼
A
t
:
t
+
T
a
,
ϵ
,
k
[
∥
ϵ
−
ϵ
θ
(
A
t
0
+
σ
k
ϵ
∣
𝐳
t
,
k
)
∥
2
]
\mathcal{L}_{\text{diff}}=\mathbb{E}_{A_{t:t+T_{a}},\epsilon,k}\left[\left\|\epsilon-\epsilon_{\theta}(A^{0}_{t}+\sigma_{k}\epsilon\mid\mathbf{z}_{t},k)\right\|^{2}\right]
(1)
III-A
2
Mixture of Experts
The Mixture of Experts (MoE) architecture enables conditional computation through a set of
N
N
“expert” networks (typically feed-forward networks) and a “router”. For an input
𝐱
\mathbf{x}
, the router computes a weighting distribution,
g
​
(
𝐱
)
g(\mathbf{x})
, which is typically generated by applying a softmax function to the output of a linear layer. The final output is a weighted combination of the outputs from the activated experts (often only the Top-k):
MoE
​
(
𝐱
)
=
∑
i
∈
Top-k
​
(
𝐱
)
g
​
(
𝐱
)
i
⋅
E
i
​
(
𝐱
)
\text{MoE}(\mathbf{x})=\sum_{i\in\text{Top-k}(\mathbf{x})}g(\mathbf{x})_{i}\cdot E_{i}(\mathbf{x})
(2)
This allows for a significant increase in model capacity without a proportional rise in computational cost, as individual experts learn specialized functions.
III-B
MoE-Enhanced Diffusion Policy (MoE-DP)
Our core contribution is the MoE-DP, which integrates an MoE
[
17
,
31
]
layer into the Diffusion Policy
[
5
]
framework. The implementation is built upon the original Diffusion Policy architecture; it takes as input a global camera view, a wrist-mounted camera view, and the robot’s proprioceptive state, processed by a standard ResNet18
[
11
]
visual encoder that is trained from scratch. By interposing the MoE layer between this visual encoder and the diffusion model, MoE-DP encourages the policy to learn a decomposed skill representation. This architecture achieves two primary goals: enhancing the policy’s robustness in multi-stage tasks by making it stage-aware, and improving the interpretability of its internal representations by encouraging specialization.
III-B
1
MoE Architecture
Our primary architectural modification is to insert an MoE layer to process the latent feature vector
𝐳
t
\mathbf{z}_{t}
from the visual encoder. Instead of directly conditioning the diffusion model on latent feature, the MoE layer dynamically routes
𝐳
t
\mathbf{z}_{t}
through a set of specialized expert networks to produce a refined conditioning feature. Each expert,
{
E
i
}
i
=
1
N
\{E_{i}\}_{i=1}^{N}
, is a multi-layer perceptron (MLP) designed to specialize in a specific phase of the manipulation task. A lightweight gating network, the
router
, computes routing weights for these
N
N
experts:
g
t
=
Softmax
​
(
W
g
​
𝐳
t
)
g_{t}=\text{Softmax}(W_{g}\mathbf{z}_{t})
(3)
where
W
g
W_{g}
is a learned weight matrix. Instead of a dense combination, we employ a sparse, Top-k routing strategy. The final conditioning vector
𝐳
t
′
\mathbf{z}^{\prime}_{t}
is a weighted combination of the outputs of only the top-
k
k
selected experts:
𝐳
t
′
=
∑
i
∈
Top-k
​
(
g
t
)
g
t
,
i
⋅
E
i
​
(
𝐳
t
)
\mathbf{z}^{\prime}_{t}=\sum_{i\in\text{Top-k}(g_{t})}g_{t,i}\cdot E_{i}(\mathbf{z}_{t})
(4)
This MoE-enhanced feature
𝐳
t
′
\mathbf{z}^{\prime}_{t}
then serves as the condition for the diffusion model
ϵ
θ
\epsilon_{\theta}
. This design encourages different experts to specialize in distinct phases of a task (skill decomposition). The router’s gating mechanism can thus re-activate an appropriate expert to retry a failed subtask, promoting stage-aware robustness.
III-B
2
Training Objective
A key challenge when training MoE models is to prevent
router collapse
[
19
,
9
]
, where the gating network learns to always select only a few dominant experts, leaving others untrained. To ensure all experts are utilized and learn meaningful specializations, we introduce an auxiliary loss,
ℒ
aux
\mathcal{L}_{\text{aux}}
, which is critical for achieving balanced and specialized expert usage.
This auxiliary loss consists of two terms. The first is a
load-balancing loss
[
19
,
9
]
, which encourages a more uniform load distribution across experts, preventing the router from consistently selecting only a few experts while leaving others untrained. This loss is computed as the scaled dot-product between the fraction of tokens dispatched to each expert and the fraction of router probability for them:
ℒ
load
=
N
​
∑
i
=
1
N
f
i
⋅
P
i
\mathcal{L}_{\text{load}}=N\sum_{i=1}^{N}f_{i}\cdot P_{i}
(5)
where
N
N
is the total number of experts. Here,
f
i
f_{i}
is the fraction of samples in the batch
ℬ
\mathcal{B}
dispatched to expert
i
i
:
f
i
=
1
B
​
∑
t
∈
ℬ
𝟏
​
{
argmax
j
​
(
p
t
,
j
)
=
i
}
f_{i}=\frac{1}{B}\sum_{t\in\mathcal{B}}\mathbf{1}\{\text{argmax}_{j}(p_{t,j})=i\}
(6)
and
P
i
P_{i}
is the average router probability for expert
i
i
across the batch:
P
i
=
1
B
​
∑
t
∈
ℬ
p
t
,
i
P_{i}=\frac{1}{B}\sum_{t\in\mathcal{B}}p_{t,i}
(7)
where
B
B
is the batch size and
p
t
,
i
p_{t,i}
is the router’s softmax output probability for sample
t
t
to expert
i
i
.
The second term is an
entropy loss
, which promotes a more structured division of labor among the experts and enhances their specialization. By encouraging the router to make confident, low-entropy (i.e., high-probability) assignments for each individual sample, it sharpens the role of each expert. This specialization is crucial for downstream goals: it improves interpretability by creating a clearer mapping between experts and skills, and it enables
high-level behavioral control
. The loss is the mean entropy of the router’s output distribution over the batch:
ℒ
entropy
=
−
1
B
​
∑
t
=
1
B
∑
i
=
1
N
p
t
,
i
​
log
⁡
(
p
t
,
i
+
ϵ
)
\mathcal{L}_{\text{entropy}}=-\frac{1}{B}\sum_{t=1}^{B}\sum_{i=1}^{N}p_{t,i}\log(p_{t,i}+\epsilon)
(8)
where
ϵ
\epsilon
is a small constant for numerical stability.
The training of MoE-DP model is guided by a composite objective function. This function combines the standard diffusion loss with auxiliary terms that encourage balanced and specialized expert utilization. The complete training objective is a weighted sum of these components:
ℒ
=
ℒ
diff
+
λ
​
ℒ
load
+
β
​
ℒ
entropy
⏟
Auxiliary Loss
\mathcal{L}=\mathcal{L}_{\text{diff}}+\underbrace{\lambda\mathcal{L}_{\text{load}}+\beta\mathcal{L}_{\text{entropy}}}_{\text{Auxiliary Loss}}
(9)
where
ℒ
diff
\mathcal{L}_{\text{diff}}
is the standard diffusion denoising loss. The
auxiliary loss
term consists of the load-balancing loss (
ℒ
load
\mathcal{L}_{\text{load}}
) and the entropy loss (
ℒ
entropy
\mathcal{L}_{\text{entropy}}
), weighted by their respective coefficients
λ
\lambda
and
β
\beta
. This combined objective guides the model to learn a set of specialized experts for different subtasks while accurately modeling the action distribution.
III-C
Skill Decomposition and Inference-Time Control of Behavior
Leveraging the auxiliary loss, MoE-DP model learns a disentangled and interpretable representation of skills, enabling effective decomposition of long-horizon, multi-stage tasks. This is achieved through the synergy of its two components. The load-balancing loss encourages a more uniform load distribution across experts, ensuring a wider range of experts are utilized during training. Meanwhile, the entropy loss incentivizes the router to produce low-entropy, high-confidence probability distributions. This ensures that for any given observation, the router’s output is sharply peaked, meaning one expert is typically selected with a probability approaching 1, while all others receive near-zero probability.
Figure 3:
Inference-time control via compositional skill decomposition.
We demonstrate that MoE-DP learns modular and reusable skills that can be flexibly recombined to form novel behaviors without re-training.
(Top)
When executing a task in its demonstrated order, the policy decomposes the process into three distinct subtasks—Subtask 1 (picking the yellow duck), Subtask 2 (picking the strawberry), and Subtask 3 (moving the bowl)—each invoking a consistent sequence of expert activations.
(Bottom)
At inference time, we manually command a novel sequence by altering the subtask order (Subtask 2 followed by Subtask 1). The policy successfully executes this new task by reordering the learned skill modules. Crucially, the expert activation pattern for an individual subtask (e.g., Subtask 1) remains consistent across both scenarios, proving that MoE-DP learns truly compositional skills that enable generalization to new task structures.
And this emergent property is the foundation for two powerful capabilities of MoE-DP. First, it enables a clear and interpretable
skill decomposition
. Because a single, dominant expert is active during each phase of a manipulation task, a direct correspondence emerges between specific experts and distinct, semantic skills (e.g., approaching, grasping, placing). This transparency allows us to analyze and understand the policy’s decision-making process in a way that is impossible with conventional architectures.
TABLE 1:
Simulation task results.
We compare the performance of MoE-DP against the baseline across all simulation tasks under both nominal (✓) and disturbed (✗) execution conditions. The Disturbance (Object) column indicates the action of resetting the object to its initial position after it has been successfully grasped. Bolded numbers indicate the highest success rate for each condition.
Task
Disturbance (Object)
Method
DP
MoE-DP
Hammer Cleanup T0
✓
86.7
84.0
✗(Hammer)
17.3
33.3
Kitchen T0
✓
93.3
80.7
✗(Cube)
32.0
48.7
✗(Pot)
18.7
62.7
Coffee Preparation T0
✓
52.7
51.3
✗(Mug)
10.0
16.0
Mug Cleanup T0
✓
59.3
62.0
✗(Mug)
32.7
35.3
Kitchen Cleanup T0
✓
52.7
96.7
✗(Hammer)
12.0
82.7
Table Cleanup T0
✓
100.0
100.0
✗(Cube)
2.0
98.0
Average
✓
74.1
79.1
✗
17.8
53.8
Second, this explicit expert-skill mapping enables direct
inference-time control of behavior
. Since the choice of expert dictates the subsequent action sequence, we can externally manipulate the router’s output to command specific behaviors. This opens up possibilities for hierarchical control, where a high-level agent—such as a human operator or a VLM—can direct the policy’s execution flow. A compelling application of this is generalizing beyond the training data’s fixed task sequences. For example, consider a policy trained exclusively on demonstrations that execute subtask A before subtask B. While a standard policy would be confined to this order, MoE-DP allows a VLM, given the instruction “Do B then A,” to simply alter the activation order of the corresponding experts. This allows the policy to generalize to novel task structures not seen in the training data. And we will talk this capability in our experiments part
IV-C
