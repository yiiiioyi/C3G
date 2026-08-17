# RecoveryChaining: Learning Local Recovery Policies for Robust Manipulation

paper_id: semanticscholar:4c590291dbbefa850d56864639a8fa4d2ada7b8b
tier: T2
source_used: html_arxiv
warning: none

## Intro

A robot trying to tidy up a house is confronted with a myriad of possible failures.
It might pick up a half-read
‘Planning Algorithms’
book from the table and try to place it in the top shelf but fail to see the objects already inside.
How does it respond when the book bumps into the clutter and starts slipping out of its hand?
One potential recovery behavior would be to first fix the slip by pushing the book against the shelf and then repositioning it for another attempt.
Humans can quickly come up with robust strategies to deal with such failures, often with just partial information.
For example, we often use our sense of touch to extract objects from a bag when we don’t have a clear view of its contents, and we use our quick reflexes to recover from slipping on a patch of ice.
However, popular model-based planning approaches
[
1
,
2
]
struggle to generate such behaviors on-the-fly because of their reliance on an approximate model of the environment.
This reliance leads to failures when the robot is faced with large inaccuracies in the model during deployment
[
3
]
.
Hence, robots are usually deployed with recovery behaviors to gracefully handle potential failures.
Common recovery strategies include retrying the previous step
[
4
]
, backtracking
[
5
]
and hand-designed corrective actions
[
6
]
.
These heuristic strategies can be sub-optimal and require significant manual engineering effort.
In this paper, we propose to use reinforcement learning (RL)
[
7
,
8
]
to automate the discovery of robust recovery behaviours for multi-step manipulation.
RL is capable of discovering and learning complex robot skills
[
9
,
10
]
but is limited by the twin problems of (1) high sample complexity and (2) significant reward shaping.
To address this,
we propose a novel hierarchical reinforcement learning (HRL) formulation
RecoveryChaining
for recovery learning that is much more sample efficient than flat RL and can solve challenging manipulation problems even with a
sparse reward
.
Our main idea is to use a hybrid action space which consists of primitive robot actions and temporally extended nominal options that transfer control to one of the model-based controllers.
During exploration, when the agent takes a nominal action at a state, it verifies in simulation whether or not the task can be solved reliably by transferring control to the nominal controllers from that state.
The verification is then used as a binary reward signal for the recovery policy.
RecoveryChaining not only learns how to recover from the immediate source of failure but also which nominal controller to recover to.
Furthermore. we propose
Lazy RecoveryChaining
that improves sample efficiency by continually training precise binary classifiers for reward generation to avoid expensive simulation of nominal options in previously visited states.
Figure 2
:
We propose an approach to learn robust recovery behaviors on top of given nominal controllers using reinforcement learning that works even with sparse rewards.
Here, the robot is trying to place a box on a shelf but accidentally collides with the shelf due to an imprecise grasp.
Using our approach, the robot learns a recovery policy from the failure state in a
hybrid
action space consisting of primitive robot actions and temporally extended nominal options that trigger a sub-sequence of the nominal controllers.
The recovery policy is trained to quickly take the robot to the precondition of one of the nominal controllers so that it can transfer control to the nominal controllers to complete the task.
Solid arrows indicate actions taken by the robot and dashed arrows other available actions.
We evaluate our approach in three multi-step manipulation tasks of pick-place, shelf, and cluttered-shelf. The results show that our approach is able to learn significantly more robust recoveries than prior methods.
In some of the shelf domain scenarios, the robot is able to learn to leverage contact with the environment to reduce uncertainty, adjust for slip, and avoid further collisions.
We also show that our approach is suitable for sim-to-real by transferring the learned skills to a physical Mitsubishi Electric Assista arm without the need of any real-world fine-tuning (see figure
1
).

## Method

We model the system as a MOMDP
[
25
]
, wherein the robot maintains an estimate
s
^
:=
(
x
,
y
^
)
assign
^
𝑠
𝑥
^
𝑦
\hat{s}:=(x,\hat{y})
over^ start_ARG italic_s end_ARG := ( italic_x , over^ start_ARG italic_y end_ARG )
of the true state
s
𝑠
s
italic_s
and acts based on
(
s
^
,
o
)
^
𝑠
𝑜
(\hat{s},o)
( over^ start_ARG italic_s end_ARG , italic_o )
, where
o
∈
O
𝑜
𝑂
o\in O
italic_o ∈ italic_O
corresponds to sensory observations such as proprioception.
Our approach, visualized in fig.
2
, involves two steps: (1)
Failure Discovery.
Nominal policies are executed under various conditions in simulation to induce and record failures.
We leverage privileged information in simulation to record both the true state
s
𝑠
s
italic_s
and the corresponding observations associated with a failure.
This allows us to directly reset to the failure in simulation during recovery learning.
(2)
Recovery Learning.
Recovery policies are learned in simulation to handle the failures collected in the previous step using reinforcement learning.
At deployment, the robot executes the nominal plan and switches to the recovery policy if a failure is detected.
V-A
Failure Discovery
Failure Detection.
We utilize a failure detector that monitors the execution of the system and raises a flag
fail-condition
if unsafe or unexpected conditions are met, for example, high end-effector forces, dropping an object, or slip. We assume that the failure detector can prevent the robot from encountering irrecoverable failures.
While we hand-design the failure detectors in our experiments, prior works have shown how they can be learned from data, e.g., Associative Skill Memories
[
27
]
flag deviation of sensor measurements from previously collected successful trajectories as a failure and
[
13
]
train a failure classifier using successful and failed trials.
We note that failure detection is an active area of research and is not guaranteed for all types of tasks.
Failure Discovery.
We discover and record potential failures
𝒟
f
⁢
a
⁢
i
⁢
l
subscript
𝒟
𝑓
𝑎
𝑖
𝑙
\mathcal{D}_{fail}
caligraphic_D start_POSTSUBSCRIPT italic_f italic_a italic_i italic_l end_POSTSUBSCRIPT
of the nominal policies by executing them from various initial conditions.
Once a failure is detected, execution is terminated and the resulting state
s
=
(
x
,
y
)
𝑠
𝑥
𝑦
s=(x,y)
italic_s = ( italic_x , italic_y )
is recorded.
Though, the robot may not have access to the true world state at test time, we can do so during training either in simulation or with extra sensors in the physical world.
This is straightforward in simulation but
can be done with extra sensing on a real system for some tasks, for example, using AprilTag markers to measure object positions. In our shelf experiments, box position is partially observable, i.e.,
y
=
p
⁢
o
⁢
s
b
⁢
o
⁢
x
𝑦
𝑝
𝑜
subscript
𝑠
𝑏
𝑜
𝑥
y=pos_{box}
italic_y = italic_p italic_o italic_s start_POSTSUBSCRIPT italic_b italic_o italic_x end_POSTSUBSCRIPT
while
y
=
{
}
𝑦
y=\{\}
italic_y = { }
in pick-place since the environment is fully observable.
V-B
Recovery Learning
Our goal is to learn a policy that reliably takes the robot to the precondition of one of the nominal policies from all the failures
𝒟
f
⁢
a
⁢
i
⁢
l
subscript
𝒟
𝑓
𝑎
𝑖
𝑙
\mathcal{D}_{fail}
caligraphic_D start_POSTSUBSCRIPT italic_f italic_a italic_i italic_l end_POSTSUBSCRIPT
.
For example, if the book in a robot’s hand slips while putting it on a shelf, recovery should regrasp the book such that the place controller can be executed.
Since the true preconditions
ℐ
i
n
⁢
o
⁢
m
superscript
subscript
ℐ
𝑖
𝑛
𝑜
𝑚
\mathcal{I}_{i}^{nom}
caligraphic_I start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT
are usually unknown, prior works
[
11
,
12
,
14
]
in recovery learning first estimate the nominal precondition
ℐ
^
i
n
⁢
o
⁢
m
superscript
subscript
^
ℐ
𝑖
𝑛
𝑜
𝑚
\hat{\mathcal{I}}_{i}^{nom}
over^ start_ARG caligraphic_I end_ARG start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT
offline.
The RL agent then computes actions to maximize the estimated precondition
r
⁢
(
s
,
a
)
=
ℐ
^
i
n
⁢
o
⁢
m
⁢
(
s
)
𝑟
𝑠
𝑎
superscript
subscript
^
ℐ
𝑖
𝑛
𝑜
𝑚
𝑠
r(s,a)=\hat{\mathcal{I}}_{i}^{nom}(s)
italic_r ( italic_s , italic_a ) = over^ start_ARG caligraphic_I end_ARG start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT ( italic_s )
.
However, accurate estimation of preconditions is highly dependent on the quality of the offline dataset making these approaches brittle and pessimistic.
To address these drawbacks, we propose an online RL approach that does not rely on known preconditions.
Instead of using learned preconditions, our main observation is that we can compute a monte-carlo estimate of the precondition of a nominal controller
π
i
n
⁢
o
⁢
m
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑖
\pi^{nom}_{i}
italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
by executing the nominal plan suffix
o
i
n
⁢
o
⁢
m
:=
(
π
i
n
⁢
o
⁢
m
,
…
,
π
k
n
⁢
o
⁢
m
)
assign
superscript
subscript
𝑜
𝑖
𝑛
𝑜
𝑚
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑖
…
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑘
o_{i}^{nom}:=(\pi^{nom}_{i},\ldots,\pi^{nom}_{k})
italic_o start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT := ( italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT , … , italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_k end_POSTSUBSCRIPT )
at the query state
s
𝑠
s
italic_s
. If the plan terminates in a state
s
′
superscript
𝑠
′
s^{\prime}
italic_s start_POSTSUPERSCRIPT ′ end_POSTSUPERSCRIPT
inside the goal, then the precondition is satisfied at
s
𝑠
s
italic_s
, i.e., the precondition can be estimated as
ℐ
i
m
⁢
c
⁢
(
s
)
=
f
g
⁢
o
⁢
a
⁢
l
⁢
(
s
′
)
subscript
superscript
ℐ
𝑚
𝑐
𝑖
𝑠
subscript
𝑓
𝑔
𝑜
𝑎
𝑙
superscript
𝑠
′
\mathcal{I}^{mc}_{i}(s)=f_{goal}(s^{\prime})
caligraphic_I start_POSTSUPERSCRIPT italic_m italic_c end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT ( italic_s ) = italic_f start_POSTSUBSCRIPT italic_g italic_o italic_a italic_l end_POSTSUBSCRIPT ( italic_s start_POSTSUPERSCRIPT ′ end_POSTSUPERSCRIPT )
.
A single monte-carlo simulation is sufficient in deterministic MDPs but an average of multiple simulations may be required in stochastic domains. We use only a single simulation in our experiments.
A Straw-man Approach.
A straw-man RL approach to leverage this observation would be to replace the learned
ℐ
i
n
⁢
o
⁢
m
subscript
superscript
ℐ
𝑛
𝑜
𝑚
𝑖
\mathcal{I}^{nom}_{i}
caligraphic_I start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
with
ℐ
i
m
⁢
c
subscript
superscript
ℐ
𝑚
𝑐
𝑖
\mathcal{I}^{mc}_{i}
caligraphic_I start_POSTSUPERSCRIPT italic_m italic_c end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
.
However, this is highly inefficient as the environment would have to execute long sequences of nominal controllers, potentially multiple times, in every step to compute the reward.
Ideally the environment need not have to repeatedly compute the monte-carlo estimates from states well outside the precondition.
RecoveryChaining.
Our key insight is
to let the RL agent decide when to estimate the precondition
.
We provide the RL agent with temporally extended
nominal
options
o
i
n
⁢
o
⁢
m
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
o^{nom}_{i}
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
which simulate the transfer of control to the nominal policy
π
i
n
⁢
o
⁢
m
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑖
\pi^{nom}_{i}
italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
.
The sequence of nominal policies
o
i
n
⁢
o
⁢
m
=
(
π
i
n
⁢
o
⁢
m
,
…
,
π
k
n
⁢
o
⁢
m
)
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑖
…
subscript
superscript
𝜋
𝑛
𝑜
𝑚
𝑘
o^{nom}_{i}=(\pi^{nom}_{i},\ldots,\pi^{nom}_{k})
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT = ( italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT , … , italic_π start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_k end_POSTSUBSCRIPT )
is then executed from that state and the resulting task success is used as a reward.
We choose to make the nominal options terminal so that the corresponding reward is independent of the policy being learned and hence is stationary.
Monte-carlo simulations are computationally more expensive than querying a learned precondition but provide a more reliable reward estimate in our experience.
RecoveryChaining MDP.
Let
A
𝐴
A
italic_A
be the original action space of the agent consisting of primitive actions and
S
𝑆
S
italic_S
be the state space.
S
𝑆
S
italic_S
contains an absorbing goal state
s
g
subscript
𝑠
𝑔
s_{g}
italic_s start_POSTSUBSCRIPT italic_g end_POSTSUBSCRIPT
and an absorbing failure state
s
f
subscript
𝑠
𝑓
s_{f}
italic_s start_POSTSUBSCRIPT italic_f end_POSTSUBSCRIPT
. If the robot satisfies
f
g
⁢
o
⁢
a
⁢
l
subscript
𝑓
𝑔
𝑜
𝑎
𝑙
f_{goal}
italic_f start_POSTSUBSCRIPT italic_g italic_o italic_a italic_l end_POSTSUBSCRIPT
, then it transitions to
s
g
subscript
𝑠
𝑔
s_{g}
italic_s start_POSTSUBSCRIPT italic_g end_POSTSUBSCRIPT
with a reward of
1
1
1
1
. If
fail-condition
is triggered instead, then it transitions to
s
f
subscript
𝑠
𝑓
s_{f}
italic_s start_POSTSUBSCRIPT italic_f end_POSTSUBSCRIPT
with a reward of
0
0
.
The RecoveryChaining MDP is defined by the tuple
(
S
r
⁢
c
,
A
r
⁢
c
,
T
r
⁢
c
,
r
r
⁢
c
,
γ
,
μ
r
⁢
c
)
superscript
𝑆
𝑟
𝑐
superscript
𝐴
𝑟
𝑐
superscript
𝑇
𝑟
𝑐
superscript
𝑟
𝑟
𝑐
𝛾
superscript
𝜇
𝑟
𝑐
(S^{rc},A^{rc},T^{rc},r^{rc},\gamma,\mu^{rc})
( italic_S start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT , italic_A start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT , italic_T start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT , italic_r start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT , italic_γ , italic_μ start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT )
where
•
S
r
⁢
c
=
S
∪
{
s
d
}
superscript
𝑆
𝑟
𝑐
𝑆
subscript
𝑠
𝑑
S^{rc}=S\cup\{s_{d}\}
italic_S start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT = italic_S ∪ { italic_s start_POSTSUBSCRIPT italic_d end_POSTSUBSCRIPT }
, where
s
d
subscript
𝑠
𝑑
s_{d}
italic_s start_POSTSUBSCRIPT italic_d end_POSTSUBSCRIPT
is a new absorbing state.
•
A
r
⁢
c
superscript
𝐴
𝑟
𝑐
A^{rc}
italic_A start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT
is a hybrid action space
A
∪
{
o
1
n
⁢
o
⁢
m
,
…
,
o
k
n
⁢
o
⁢
m
}
𝐴
subscript
superscript
𝑜
𝑛
𝑜
𝑚
1
…
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑘
A\cup\{o^{nom}_{1},\ldots,o^{nom}_{k}\}
italic_A ∪ { italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT 1 end_POSTSUBSCRIPT , … , italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_k end_POSTSUBSCRIPT }
consisting of primitive actions and terminal nominal options that transfer control to the nominal policies.
•
The agent transitions to
s
d
subscript
𝑠
𝑑
s_{d}
italic_s start_POSTSUBSCRIPT italic_d end_POSTSUBSCRIPT
after executing
o
i
n
⁢
o
⁢
m
⁢
∀
i
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
for-all
𝑖
o^{nom}_{i}\ \forall\ i
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT ∀ italic_i
if it does not transition to the goal.
•
r
r
⁢
c
⁢
(
s
∈
S
)
=
f
g
⁢
o
⁢
a
⁢
l
⁢
(
s
)
superscript
𝑟
𝑟
𝑐
𝑠
𝑆
subscript
𝑓
𝑔
𝑜
𝑎
𝑙
𝑠
r^{rc}(s\in S)=f_{goal}(s)
italic_r start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT ( italic_s ∈ italic_S ) = italic_f start_POSTSUBSCRIPT italic_g italic_o italic_a italic_l end_POSTSUBSCRIPT ( italic_s )
,
r
r
⁢
c
⁢
(
s
d
)
=
0
superscript
𝑟
𝑟
𝑐
subscript
𝑠
𝑑
0
r^{rc}(s_{d})=0
italic_r start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT ( italic_s start_POSTSUBSCRIPT italic_d end_POSTSUBSCRIPT ) = 0
.
•
μ
r
⁢
c
=
𝒟
f
⁢
a
⁢
i
⁢
l
superscript
𝜇
𝑟
𝑐
subscript
𝒟
𝑓
𝑎
𝑖
𝑙
\mu^{rc}=\mathcal{D}_{fail}
italic_μ start_POSTSUPERSCRIPT italic_r italic_c end_POSTSUPERSCRIPT = caligraphic_D start_POSTSUBSCRIPT italic_f italic_a italic_i italic_l end_POSTSUBSCRIPT
The hybrid action space is visulialized in figure
4
.
Intuitively, when the agent is far away from the precondition
ℐ
i
n
⁢
o
⁢
m
subscript
superscript
ℐ
𝑛
𝑜
𝑚
𝑖
\mathcal{I}^{nom}_{i}
caligraphic_I start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
and executes
o
i
n
⁢
o
⁢
m
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
o^{nom}_{i}
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
, it gets no reward.
After a few trials and errors, the agent identifies states that lie outside the precondition and stops executing the nominal option from those states.
On the other hand, as the agent gets closer to the precondition, it receives higher rewards upon executing
o
i
n
⁢
o
⁢
m
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
o^{nom}_{i}
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
and implicitly learns that it is inside the desired precondition.
This approach has three key advantages:
1.
The agent implicitly learns the nominal preconditions through trial and error and stops computing monte-carlo estimates for nominal controllers that are not applicable.
2.
The ability to try all the nominal policies allows the agent to potentially discover novel ways to reuse them.
3.
The agent is not obligated to recover to any precondition.
If the correct recovery is to completely avoid the nominal policies then it can discover such strategies.
V-C
Lazy RecoveryChaining
Simulation of temporally extended nominal options is the most computationally expensive step in RecoveryChaining. In fact, as recovery policy improves, it spends an increasingly greater chunk of its time evaluating these nominal actions in known good states because these yield positive rewards. However, this is inefficient, as we would rather explore uncertain and previously unvisited regions. To address this, we propose to continually learn regions in which the nominal option is highly likely to succeed using a conservative binary classifier,
α
𝛼
\alpha
italic_α
. Specifically, for every nominal option
o
i
n
⁢
o
⁢
m
subscript
superscript
𝑜
𝑛
𝑜
𝑚
𝑖
o^{nom}_{i}
italic_o start_POSTSUPERSCRIPT italic_n italic_o italic_m end_POSTSUPERSCRIPT start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
, we train a precise binary classifier
α
i
subscript
𝛼
𝑖
\alpha_{i}
italic_α start_POSTSUBSCRIPT italic_i end_POSTSUBSCRIPT
using data from its previous mote-carlo rollouts. If the RL agent selects a nominal option from a state where the classifier is confident of success, we lazily assign a positive reward instead of executing the full rollout.
To mitigate approximation error in classification and hence reward generation, we utilize two strategies. First, we ensure low false positive rates by training binary classifiers with high precision. In our experiments, we use XGBoost
[
28
]
to learn probabilistic classifiers and select thresholds that guarantee high precision. We continually retrain these classifiers using on-policy data and apply them only when their precision meets a stringent threshold (
≥
0.95
)
\geq 0.95)
≥ 0.95 )
.
Second, to mitigate bias and maintain a balanced dataset, we randomly perform monte-carlo rollouts with a small (
20
%
percent
20
20\%
20 %
) probability even when the classifiers are confident.
Figure 4
:
We use a hybrid action space for reinforcement learning.
It consists of both primitive robot actions and nominal options that transfer control to a sequence of nominal policies that can take it to the goal if applied successfully.
