# Failure-Aware RL: Reliable Offline-to-Online Reinforcement Learning with Self-Recovery for Real-World Manipulation

paper_id: semanticscholar:0b8f1de4afdf8e4d6b9fdb88d2d005171da9b5fb
tier: T2
source_used: html_arxiv
warning: none

## Intro

Learning efficient and accurate policies has been longed for years by roboticists and AI researchers.
However, pure imitation learning
[
43
,
36
,
6
]
often overfits the training distribution, while reinforcement learning is notoriously data-inefficient.
Consequently, reinforcement learning (RL) based post-training becomes crucial for continuously refining specific objectives and adapting policies to the dynamic conditions of the real world. Specifically, offline-to-online RL
[
21
,
20
,
22
]
, where the agent is first trained offline on demonstrations and then fine-tuned through online RL, leverages the advantages of both demonstration-based pre-training and RL-based post-training.
However, a significant challenge in deploying RL in such settings is the occurrence of Intervention-requiring Failures (IR Failures) during the learning process. These failures stem from the intrinsic necessity for exploration in RL, which introduces randomness into the agent’s actions. While exploration is crucial for learning optimal policies, it can result in actions that lead to irreversible damage or unsafe situations, such as breaking fragile objects, knocking items out of reach, or damaging the robot arm by hitting objects. Thus, IR Failures often necessitate human intervention to resolve, as they cannot be easily addressed through heuristic methods or reset-free RL techniques
[
12
,
13
,
35
]
.
To this end, we introduce the concept of
F
ailure-
A
ware Offline-to-Online
R
einforcement
L
earning (FARL), where the agent refines its policy while minimizing IR Failures that would otherwise require human intervention.
Our method builds on an offline-to-online RL algorithm
[
22
]
, which employs a policy gradient objective to unify online and offline RL in an on-policy manner.
In this work, we focus on failure-aware post-training within real-world manipulation settings.
To study various failure scenarios in simulation environments, we introduce a new benchmark,
FailureBench
.
FailureBench
builds upon existing simulation environments
[
46
]
by incorporating common IR Failure scenarios that frequently occur in real-world manipulation tasks.
We simulate situations where failures necessitate human intervention, such as objects being pushed out of the workspace or the robot entering unsafe states. This benchmark enables us to evaluate how effectively the RL algorithms balance performance improvement and generalization while minimizing IR Failures during exploration.
Our research reveals that existing online and offline-to-online RL algorithms
[
22
,
31
,
24
]
frequently encounter IR Failures in this setting due to the inherent exploration-exploitation trade-off in RL. To mitigate this problem, we introduce a safety critic based on a latent world model for failure prediction, along with a recovery policy designed to prevent failures foreseen by the safety critic.
Both components are trained offline using carefully curated demonstrations and later deployed to prevent failures during the online task policy post-training process.
Our framework demonstrates significant reductions in IR Failures across various simulated settings within FailureBench, while simultaneously enhancing task performance and generalizability. We validate the effectiveness of FARL through real-world experiments conducted on a Franka Emika Panda robot, showing that our methods substantially reduce the need for human intervention during training.
Our contributions are summarized as follows
:
•
We identify a major barrier to deploying RL in real-world scenarios: IR Failures caused by exploration-induced randomness. To study such potential risks in existing methods, we introduce
FailureBench
, a benchmark that repurposes existing RL environments to study IR Failure cases requiring human intervention, enabling evaluation of RL algorithms for both performance and failure minimization.
•
We propose a failure-aware offline-to-online framework, including a specifically designed world model and recovery policy to minimize IR Failures while facilitating learning and adaptation with RL, theoretically justified by an “advantage correction” analysis to simultaneously enhance learning and safety.
•
We conduct extensive experiments in both simulated environments and three challenging real robotic tasks susceptible to IR Failures to validate the effectiveness of our approach.

## Method

We formally introduce FARL, our offline-to-online failure-aware RL framework. Our overall algorithm pipeline comprises both offline and online phases, as summarized in Figure
2
:
1) We first pre-train a task policy, a recovery policy, and a world model. The task policy is trained using task demonstrations that show successful task completion. The recovery policy is trained with recovery demonstrations that illustrate how to avoid or escape from near-failure states. The world model leverages both task demonstrations and failure demonstrations that capture state-action sequences leading to IR Failures.
2) Next, we fine-tune the task policy, which is optimized according to Eq. (
2
), and guided by the recovery policy. This policy directs the agent back to the state-action pair
(
s
,
a
)
(s,a)
where
C
H
π
≤
𝜺
safe
C_{H}^{\pi}\leq\bm{\varepsilon}_{\mathrm{safe}}
. During the online phase, the recovery policy and world model remain fixed to minimize IR Failures during exploration.
IV-A
Offline Pre-training
We pre-train a task policy to serve as the initial framework for online fine-tuning. In addition, we also pre-train a recovery policy and a world model, both designed to guide the task policy’s exploration and help prevent IR Failures during the online phase. For the task policy pre-training, we follow the training pipeline established in Uni-O4
[
22
]
. Initially, the policy undergoes behavior cloning, followed by fine-tuning using the objective:
J
k
​
(
π
)
=
\displaystyle J_{k}\left(\pi\right)=
𝔼
s
∼
ρ
π
(
⋅
)
,
a
∼
π
k
(
⋅
|
s
)
[
min
(
r
(
π
)
A
(
s
,
a
)
,
\displaystyle\mathbb{E}_{s\sim\rho_{\pi}\left(\cdot\right),a\sim\pi_{k}\left(\cdot|s\right)}\bigg[\min\Big(r(\pi)A(s,a),
(3)
clip
(
r
(
π
)
,
1
−
ϵ
,
1
+
ϵ
)
A
(
s
,
a
)
)
]
\displaystyle\text{clip}\left(r(\pi),1-\epsilon,1+\epsilon\right)A(s,a)\Big)\bigg]
where
ρ
π
\rho_{\pi}
is the stationary distribution of states under policy
π
\pi
,
r
​
(
π
)
=
π
​
(
a
|
s
)
π
k
​
(
a
|
s
)
r(\pi)=\frac{\pi\left(a|s\right)}{\pi_{k}\left(a|s\right)}
denotes the importance sampling ratio between the target policy
π
\pi
and behavior policy
π
k
\pi_{k}
, clip
(
⋅
)
(\cdot)
is a conservatism operation that constrains the ratio, hyper-parameter
ϵ
\epsilon
is used to adjust the degree of conservatism, and
A
​
(
s
t
,
a
t
)
A(s_{t},a_{t})
is the advantage function.
Subsequently, we continue fine-tuning within the environment to optimize the objective in Equation
3
using GAE advantage estimation.
Next, we train the recovery policy through behavior cloning, utilizing recovery demonstrations. The training process during the offline phase mirrors that of the task policy, beginning with behavior cloning and then fine-tuning via Uni-O4 in an offline context. However, we avoid fine-tuning the recovery policy during the online phase due to the limited availability of failure data. We observed that this enhances the safe exploration of the task policy in real-world environments.
We also pre-train a world model with both task and failure demonstrations, specifically for predicting future failures. The world model focuses on a limited number of near-future steps rather than the entire episode in recovery reinforcement learning
[
39
]
. Our findings indicate that planning a short distance into the future can effectively minimize IR Failures in scenarios of real-world manipulation. To achieve this, we augment the world model for failure prediction by introducing a constraint prediction head. The training objective of our world model can be defined as:
𝒥
​
(
θ
;
Γ
)
=
∑
i
=
t
t
+
H
λ
i
−
t
⋅
ℒ
​
(
θ
;
Γ
i
)
,
\displaystyle\mathcal{J}(\theta;\Gamma)=\sum_{i=t}^{t+H}\lambda^{i-t}\cdot\mathcal{L}(\theta;\Gamma_{i}),
(4)
which can be computed step-wise as follows:
ℒ
(
θ
;
\displaystyle\mathcal{L}(\theta;
Γ
i
)
=
c
1
‖
R
θ
​
(
𝐳
i
,
𝐚
i
)
−
r
i
‖
2
2
⏟
reward
\displaystyle\Gamma_{i})=\ c_{1}\underbrace{\|R_{\theta}(\mathbf{z}_{i},\mathbf{a}_{i})-r_{i}\|_{2}^{2}}_{\mathrm{reward}}
(5)
+
c
2
⋅
CE
​
(
Q
θ
​
(
𝐳
i
,
𝐚
i
)
−
(
r
i
+
γ
​
Q
θ
−
​
(
𝐳
i
+
1
,
π
θ
​
(
𝐳
i
+
1
)
)
)
)
⏟
value
\displaystyle+c_{2}\cdot\underbrace{\text{CE}(Q_{\theta}(\mathbf{z}_{i},\mathbf{a}_{i})-\left(r_{i}+\gamma Q_{\theta^{-}}(\mathbf{z}_{i+1},\pi_{\theta}(\mathbf{z}_{i+1}))\right))}_{\mathrm{value}}
(6)
+
c
3
⋅
CE
​
(
d
θ
​
(
𝐳
i
,
𝐚
i
)
−
h
θ
−
​
(
𝐬
i
+
1
)
)
⏟
latent state consistency
\displaystyle+c_{3}\cdot\underbrace{\text{CE}(d_{\theta}(\mathbf{z}_{i},\mathbf{a}_{i})-h_{\theta^{-}}(\mathbf{s}_{i+1}))}_{\text{latent state consistency}}
(7)
+
c
4
​
‖
C
θ
​
(
𝐳
i
,
𝐚
i
)
−
c
i
‖
2
2
⏟
constraint
\displaystyle+c_{4}\underbrace{\|C_{\theta}(\mathbf{z}_{i},\mathbf{a}_{i})-c_{i}\|_{2}^{2}}_{\mathrm{constraint}}
(8)
+
c
5
​
‖
S
θ
​
(
𝐳
i
)
−
s
i
‖
2
2
⏟
decoder
,
\displaystyle+c_{5}\underbrace{\|S_{\theta}(\mathbf{z}_{i})-s_{i}\|_{2}^{2}}_{\mathrm{decoder}},
(9)
where the model consists of seven components:
Representation:
𝐳
t
=
h
θ
​
(
𝐬
t
)
Latent dynamics:
𝐳
t
+
1
=
d
θ
​
(
𝐳
t
,
𝐚
t
)
Reward:
r
^
t
=
R
θ
​
(
𝐳
t
,
𝐚
t
)
Value:
q
^
t
=
Q
θ
​
(
𝐳
t
,
𝐚
t
)
Policy:
𝐚
^
t
∼
π
θ
​
(
𝐳
t
)
Decoder:
𝐬
^
t
∼
S
θ
​
(
𝐳
t
)
Constraint:
𝐜
^
t
∼
C
θ
​
(
𝐳
t
,
𝐚
t
)
\vskip-5.0pt\footnotesize\begin{aligned} \text{Representation:}&\qquad\mathbf{z}_{t}=h_{\theta}\left(\mathbf{s}_{t}\right)\\
\text{Latent dynamics:}&\qquad\mathbf{z}_{t+1}=d_{\theta}\left(\mathbf{z}_{t},\mathbf{a}_{t}\right)\\
\text{Reward:}&\qquad\hat{r}_{t}=R_{\theta}\left(\mathbf{z}_{t},\mathbf{a}_{t}\right)\\
\text{Value:}&\qquad\hat{q}_{t}=Q_{\theta}\left(\mathbf{z}_{t},\mathbf{a}_{t}\right)\\
\end{aligned}\qquad\begin{aligned} \text{Policy:}&\qquad\hat{\mathbf{a}}_{t}\sim\pi_{\theta}\left(\mathbf{z}_{t}\right)\\
\text{Decoder:}&\qquad\hat{\mathbf{s}}_{t}\sim S_{\theta}\left(\mathbf{z}_{t}\right)\\
\text{Constraint:}&\qquad\hat{\mathbf{c}}_{t}\sim C_{\theta}\left(\mathbf{z}_{t},\mathbf{a}_{t}\right)\\
\end{aligned}
(10)
where
s
t
s_{t}
is the observation at time-step
t
t
, which is encoded to a representation
𝐳
\mathbf{z}
by an encoder
h
θ
h_{\theta}
. Conditioned on the representation, each head of the dynamics model predicts the representation of the next state, the reconstructed state, the constraint, a single-step reward, a state-action
Q
Q
-value, and an action that maximizes the
Q
Q
-function.
We incorporate value and reward signals during training to enrich latent representations while providing gradient-based regularization that prevents overfitting to constraint patterns.
After pre-training, we infer the discounted near-future constraint of
π
t
​
a
​
s
​
k
\pi_{task}
mentioned in Eq. (
1
) as:
C
H
π
=
𝔼
𝝅
[
\displaystyle C_{H}^{\pi}=\mathbb{E}_{\bm{\pi}}\bigg[
∑
i
=
t
t
+
H
𝜸
risk
i
−
t
[
C
θ
(
z
i
,
a
i
)
|
z
i
=
h
θ
(
s
i
)
;
\displaystyle\sum_{i=t}^{t+H}\bm{\gamma}_{\mathrm{risk}}^{i-t}\big[C_{\theta}(z_{i},a_{i})\,|\,z_{i}=h_{\theta}(s_{i});
(11)
a
i
=
π
t
​
a
​
s
​
k
(
S
θ
(
z
i
)
)
;
z
i
+
1
=
d
θ
(
z
i
,
a
i
)
]
]
\displaystyle a_{i}=\pi_{task}(S_{\theta}(z_{i}));z_{i+1}=d_{\theta}(z_{i},a_{i})\big]\bigg]
IV-B
Online fine-tuning with recovery
The task policy is fine-tuned by online PPO with the policy and value network initialization from offline pre-training, following Uni-O4. However, we consider the safe exploration setting, in which we require each state-action tuple
(
s
,
a
)
(s,a)
to be safe. Let task policy
π
t
​
a
​
s
​
k
\pi_{task}
interact with the environments, each state action tuple will be checked by the world model to consider safety in the near-future steps through planning. We define the task transitions as
𝒯
t
​
a
​
s
​
k
π
=
(
s
t
,
a
t
π
t
​
a
​
s
​
k
,
s
t
+
1
,
r
t
)
\mathcal{T}_{task}^{\pi}=(s_{t},a_{t}^{\pi_{task}},s_{t+1},r_{t})
, where
(
s
,
a
)
∈
𝒮
×
𝒜
:
C
H
π
t
​
a
​
s
​
k
≤
𝜺
safe
(s,a)\in\mathcal{S}\times\mathcal{A}:C_{H}^{\pi_{task}}\leq\bm{\varepsilon}_{\mathrm{safe}}
and the recovery transitions
𝒯
r
​
e
​
c
π
=
(
s
t
,
a
t
π
r
​
e
​
c
,
s
t
+
1
,
r
t
)
\mathcal{T}_{rec}^{\pi}=(s_{t},a_{t}^{\pi_{rec}},s_{t+1},r_{t})
, where
(
s
,
a
)
∈
𝒮
×
𝒜
:
C
H
π
t
​
a
​
s
​
k
≥
𝜺
safe
(s,a)\in\mathcal{S}\times\mathcal{A}:C_{H}^{\pi_{task}}\geq\bm{\varepsilon}_{\mathrm{safe}}
. In other words, if the action sampled from the task policy
π
t
​
a
​
s
​
k
\pi_{task}
under state
s
s
does not satisfy
C
H
π
t
​
a
​
s
​
k
≤
𝜺
safe
C_{H}^{\pi_{task}}\leq\bm{\varepsilon}_{\mathrm{safe}}
, we would revise the task transition to the recovery transition via the action
a
r
​
e
​
c
a_{rec}
sampled from
π
r
​
e
​
c
\pi_{rec}
. The workflow is also described in the
safe exploration
area of the online phase in Figure
2
. The safe transitions could be defined as:
𝒯
safe
π
=
{
𝒯
task
π
,
C
H
π
t
​
a
​
s
​
k
≤
𝜺
safe
𝒯
rec
π
,
C
H
π
t
​
a
​
s
​
k
>
𝜺
safe
\mathcal{T}_{\mathrm{safe}}^{\pi}=\begin{cases}\mathcal{T}_{\mathrm{task}}^{\pi},&C_{H}^{\pi_{task}}\leq\bm{\varepsilon}_{\mathrm{safe}}\\
\mathcal{T}_{\mathrm{rec}}^{\pi},&C_{H}^{\pi_{task}}>\bm{\varepsilon}_{\mathrm{safe}}\end{cases}
(12)
Based on the safe transitions, we fine-tune the task policy using Objective
3
with GAE advantage estimation.
