# Rewind-IL: Online Failure Detection and State Respawning for Imitation Learning

paper_id: semanticscholar:31aa1da03b31cf1e83af874c98d68d6888bd105f
tier: T2
source_used: html_arxiv
warning: none

## Intro

Imitation learning (IL) has become a practical paradigm for teaching robots complex manipulation skills directly from expert demonstrations, particularly in settings where specifying rewards or controllers by hand is difficult
[
1
,
2
,
3
]
. Recent visuomotor policy architectures have substantially improved long-horizon performance by predicting temporally extended action sequences rather than single-step controls
[
4
,
5
]
. Despite these advances, action-chunked imitation policies can remain brittle at deployment time. Small execution errors, perception shifts, object motion, or missed contacts can push the robot into states that are not well covered by the demonstration distribution. Once this occurs, the policy may continue producing actions that are locally consistent with its internal rollout while no longer making task progress. In practice, this often leads to failure modes such as dropped objects, misaligned placements, or incomplete subtask transitions, after which the robot is unable to recover and the episode terminates unsuccessfully.
Figure 2
:
Overview of the
Rewind-IL
framework.
(Left) Offline Staging:
Successful policy rollouts are used to construct a viable CP threshold for failure detection. Concurrently, a VLM extracts meaningful keyframes from demonstration videos to generate a checkpoint database.
(Right) Online Policy Deployment:
TIDE flags failures, and the policy returns to a checkpointed state.
Reliable deployment requires answering two questions online:
when
to intervene and
where
to return. Prior runtime monitors identify anomalous states but typically stop at failure flagging without providing recovery. Methods that adapt action generation at test time still assume the policy can continue from the current state, forgoing explicit state restoration. We introduce Rewind-IL, a training-free online safeguard that separates failure detection from recovery target selection, grounding both in signals inherent to the trained policy and demonstration data. For detection, Rewind-IL monitors internal self-consistency via
Temporal Inter-chunk Discrepancy Estimate (TIDE)
: the disagreement between the current action chunk and the plan predicted one step prior. A sharp rise signals that the policy is reconsidering its near-future plan after an unexpected state. This signal is calibrated with split conformal prediction, yielding a threshold derived solely from successful rollouts.
For recovery, Rewind-IL constructs an offline checkpoint database of semantically verified intermediate states. A VLM identifies recovery timestamps from training demonstrations (e.g., completed grasps, subgoal transitions), and the frozen policy encoder extracts compact latent templates at those frames. Online, Rewind-IL tracks cosine similarity between the current observation embedding and each template, snapshotting the action at peak similarity. Upon failure, the system replays the latest peaked checkpoint action, clears stale policy memory, and restarts inference cleanly. The result is a lightweight safeguard requiring no retraining, no failure data, and no auxiliary controller, built entirely from signals available in standard imitation learning pipelines.
We evaluate Rewind-IL on real-world bimanual manipulation tasks and in simulation. TIDE achieves strong failure-detection performance, and the full Rewind-IL framework substantially improves task success both under natural execution failures and adversarial disturbances.
Concretely, the contributions of this paper include:
1.
Rewind-IL
, an online safeguard framework designed to efficiently detect task failures over generative imitation learning polices based on action chunking;
2.
Temporal Inter-chunk Discrepancy Estimate (TIDE)
, a policy self-consistency signal calibrated by conformal prediction for zero-shot failure detection, together with a VLM-guided checkpoint construction pipeline for selecting semantically meaningful recovery targets;
3.
We demonstrate on real-world and simulated long-horizon manipulation tasks that Rewind-IL markedly improves robustness and task success, including under adversarial disturbances.

## Method

IV-A
Overview
Rewind-IL is a training-free online safeguard framework for generative action-chunked robot policies that provides two capabilities: (1) zero-shot
real-time failure detection
based on the internal self-consistency of the policy’s action predictions, and (2)
state respawning
that physically returns the robot to a semantically verified safe intermediate state when a failure is flagged. The framework is broadly illustrated in Figure
2
. In this paper, we instantiate Rewind-IL with ACT as baseline visuomotor policy; the framework is designed to apply broadly to action-chunked policies.
Calibration Phase (Offline):
After training, the policy is rolled out to obtain
N
N
successful episodes which form a calibration set. At every frame
Temporal Inter-chunk Discrepancy Estimate
(TIDE) values are recorded to form a calibration corpus from which a statistically motivated failure threshold
q
^
\hat{q}
is derived via split conformal prediction
[
13
]
.
Checkpoint Database Construction (Offline):
Independently, a vision-language model (VLM) inspects the visual observations
𝐈
t
\mathbf{I}_{t}
from each training episode and identifies a fixed set of
K
K
semantically meaningful recovery timestamps per episode. The frozen policy is then run on those frames to extract compact latent feature vectors. A kernel density estimation (KDE) based template selection step identifies the most representative per-slot embedding across episodes. All templates are stored in a
checkpoint feature database
.
Inference Phase (Online):
At each timestep the postprocessor
(i)
computes the TIDE signal and checks whether it exceeds
q
^
\hat{q}
,
(ii)
measures the cosine similarity of the current latent feature against every template in the checkpoint database, and
(iii)
updates per-slot running-maximum bookkeeping and action snapshots. When a failure is detected and a
peaked
slot is available,
Rewind-IL
replays the corresponding action snapshot, clears all policy caches, and restarts inference from a clean state.
Algorithm
˜
1
summarizes the online loop and Figure
LABEL:fig:teaser
depicts an example rollout.
Input:
Policy
π
θ
\pi_{\theta}
, templates
{
𝐭
^
k
}
k
=
1
K
\{\hat{\mathbf{t}}_{k}\}_{k=1}^{K}
, threshold
q
^
\hat{q}
, peak gap
Δ
peak
\Delta_{\mathrm{peak}}
Initialize template slot trackers
for
each timestep
t
=
0
,
1
,
2
,
…
t=0,1,2,\ldots
do
Observe
o
t
o_{t}
; run
π
θ
​
(
o
t
)
→
(
a
t
,
𝐀
~
t
,
𝐟
t
)
\pi_{\theta}(o_{t})\to(a_{t},\tilde{\mathbf{A}}_{t},\mathbf{f}_{t})
TIDE
t
←
compute_tide
​
(
𝐀
~
t
,
𝐀
^
t
−
1
)
\text{TIDE}_{t}\leftarrow\text{compute\_tide}(\tilde{\mathbf{A}}_{t},\hat{\mathbf{A}}_{t-1})
update_slots
(
𝐟
t
,
a
t
)
(\mathbf{f}_{t},a_{t})
if
TIDE
t
>
q
^
\mathrm{TIDE}_{t}>\hat{q}
and
∃
k
:
peaked
k
\exists k:\,\mathrm{peaked}_{k}
then
k
∗
←
k^{*}\leftarrow
latest peaked slot
Execute recovery action
a
k
∗
∗
a_{k^{*}}^{*}
Reset ensembler and action queue
else
Execute normal action
a
t
a_{t}
end if
end for
Algorithm 1
Rewind-IL Online Inference Loop
IV-B
Error Flagging via TIDE
Temporal Inter-chunk Discrepancy Estimate:
A baseline visuomotor policy’s temporal ensembler
[
4
]
maintains an aggregated action plan
𝐀
^
t
−
1
∈
ℝ
B
×
T
×
D
\hat{\mathbf{A}}_{t-1}\in\mathbb{R}^{B\times T\times D}
assembled from prior inference steps, where
B
B
is batch size,
T
T
is the overlap length with the new chunk, and
D
D
is the action dimension. At step
t
t
the policy produces a fresh chunk
𝐀
~
t
∈
ℝ
B
×
T
′
×
D
\tilde{\mathbf{A}}_{t}\in\mathbb{R}^{B\times T^{\prime}\times D}
with
T
′
≥
T
T^{\prime}\geq T
. We align the first
T
T
steps and compute the mean squared discrepancy:
TIDE
t
=
1
B
​
D
​
T
​
∑
b
,
d
,
τ
(
A
^
t
−
1
,
τ
,
d
(
b
)
−
A
~
t
,
τ
,
d
(
b
)
)
2
\mathrm{TIDE}_{t}=\frac{1}{BDT}\sum_{b,d,\tau}\bigl(\hat{A}^{(b)}_{t-1,\tau,d}-\tilde{A}^{(b)}_{t,\tau,d}\bigr)^{2}
(4)
This signal measures how much the policy’s current belief about the near future diverges from what it predicted one step ago.
The temporal ensembler in ACT
[
4
]
is predicated on the assumption that overlapping chunk predictions are mutually consistent under nominal execution: it is precisely this consistency that makes averaging across chunks meaningful.
TIDE formalizes this implicit design assumption as an explicit runtime criterion.
Proposition 1
(Temporal consistency)
.
Let
ℳ
\mathcal{M}
be the manifold of states covered by training demonstrations, and let
o
t
o_{t}
denote a compact observation (e.g. proprioceptive state or encoder latent).
Assume
π
θ
\pi_{\theta}
is locally
L
L
-Lipschitz on
ℳ
\mathcal{M}
(i.e.
‖
π
θ
​
(
o
)
−
π
θ
​
(
o
′
)
‖
≤
L
​
‖
o
−
o
′
‖
\|\pi_{\theta}(o)-\pi_{\theta}(o^{\prime})\|\leq L\|o-o^{\prime}\|
for
o
,
o
′
∈
ℳ
o,o^{\prime}\in\mathcal{M}
) and approximately unimodal on
ℳ
\mathcal{M}
.
If
o
t
∈
ℳ
o_{t}\in\mathcal{M}
and
‖
o
t
−
o
t
−
1
‖
2
≤
ϵ
\|o_{t}-o_{t-1}\|_{2}\leq\epsilon
, then
TIDE
t
≲
L
2
​
ϵ
2
\mathrm{TIDE}_{t}\lesssim L^{2}\epsilon^{2}
.
When
o
t
∉
ℳ
o_{t}\notin\mathcal{M}
, the local Lipschitz constant may grow sharply or a mode switch may occur, causing
TIDE
t
\mathrm{TIDE}_{t}
to substantially exceed this bound.
The bound follows because aligning the first
T
T
steps makes both tensors predictions for the same future window, so the Lipschitz condition directly gives
∥
𝐀
~
t
[
:
T
]
−
𝐀
^
t
−
1
∥
≲
L
ϵ
\|\tilde{\mathbf{A}}_{t}[:T]-\hat{\mathbf{A}}_{t-1}\|\lesssim L\epsilon
; squaring yields
TIDE
t
≲
L
2
​
ϵ
2
\mathrm{TIDE}_{t}\lesssim L^{2}\epsilon^{2}
. Locality relaxes the impractical requirement of a finite global Lipschitz constant; unimodality excludes intent switches on strongly multimodal tasks (rare within a single manipulation phase);
≲
\lesssim
accounts for
𝐀
^
t
−
1
\hat{\mathbf{A}}_{t-1}
being a smoothed aggregate, whose averaging further suppresses nominal variation.
Failure detection via conformal prediction:
A failure is flagged when:
is
​
_
​
failing
​
(
t
)
=
𝟏
​
[
TIDE
t
>
q
^
]
.
\mathrm{is\_failing}(t)=\mathbf{1}\!\bigl[\,\mathrm{TIDE}_{t}>\hat{q}\,\bigr].
(5)
The threshold
q
^
\hat{q}
is determined offline using split conformal prediction
[
13
]
, following the approach of
[
12
]
. Let
𝒮
cal
=
{
s
1
,
…
,
s
n
}
\mathcal{S}_{\mathrm{cal}}=\{s_{1},\dots,s_{n}\}
be the per-frame TIDE values collected from calibration rollouts on held-out
successful
episodes (trimming
Δ
\Delta
boundary frames per episode to exclude transient startup and completion artifacts). The threshold is set at the empirical
(
1
−
α
)
(1\!-\!\alpha)
-quantile. We use
α
=
0.001
\alpha=0.001
in all experiments. Figure
3
illustrates how TIDE is used to flag a execution failure.
Figure 3
:
Illustration of nominal timestep (shown in green) below TIDE threshold versus first point of failure (shown in red).
IV-C
Offline Checkpoint Database Construction
The checkpoint database is built on the training dataset and the trained policy. It is the output of two sequential stages: semantic identification of safe recovery timestamps by a VLM, and extraction of compact latent feature templates at those timestamps.
VLM-guided safe timestamp identification:
For each episode in the training dataset, we render a short video clip and query a VLM (e.g., Gemini 3.1 Pro) to identify timesteps at which the robot reaches an unambiguous, task-consistent intermediate state suitable for recovery, for instance immediately after a grasp closes, or at the transition between sub-goals. The VLM returns an ordered list of
K
K
per-episode timestamps
{
t
1
(
e
)
,
…
,
t
K
(
e
)
}
\bigl\{t_{1}^{(e)},\dots,t_{K}^{(e)}\bigr\}
, which we call
slot timestamps
. This step is fully offline and model-agnostic: manual annotation is a viable substitute, as each episode requires identifying only
K
K
salient frames.
Figure 4
:
Visualization of online similarity tracking for
Toolbox and Knife
task. The similarity curves denote the per-slot cosine similarity to reference checkpoint latent features. For each subtask, the respective chosen checkpoint is highlighted above.
Policy feature extraction:
At each verified checkpoint frame
(
e
,
t
k
(
e
)
)
(e,t_{k}^{(e)})
we perform a single forward pass of the frozen policy and capture the observation-conditioned part of the policy encoder’s output, which is a token sequence
(
f
0
,
f
1
,
…
,
f
L
−
1
)
∈
ℝ
L
×
d
(f_{0},f_{1},\dots,f_{L-1})\in\mathbb{R}^{L\times d}
. We mean-pool the observation-conditioned tokens:
𝐟
enc
=
1
L
​
∑
i
=
0
L
−
1
f
i
∈
ℝ
d
.
\mathbf{f}_{\mathrm{enc}}=\frac{1}{L}\sum_{i=0}^{L-1}f_{i}\;\in\mathbb{R}^{d}.
(6)
This
d
d
-dimensional vector summarizes the policy’s semantic interpretation of the current observation.
KDE-based representative template selection:
For slot
k
k
, the cross-episode feature vectors
{
𝐟
k
(
e
)
}
e
=
1
E
\{\mathbf{f}_{k}^{(e)}\}_{e=1}^{E}
form a point cloud in
ℝ
d
\mathbb{R}^{d}
. A simple mean
𝐟
¯
k
=
1
E
​
∑
e
𝐟
k
(
e
)
\bar{\mathbf{f}}_{k}=\frac{1}{E}\sum_{e}\mathbf{f}_{k}^{(e)}
blurs together distinct execution trajectories and may not correspond to any real robot state. Instead, we select the single most
representative
episode embedding using kernel density estimation.
Since the feature vectors are high-dimensional, we first apply PCA retaining a fraction
r
=
0.95
r=0.95
of the total variance, projecting the cloud to
d
pca
≪
d
d_{\mathrm{pca}}\ll d
dimensions. We then fit a Gaussian KDE with the Silverman bandwidth
[
22
]
:
h
=
σ
¯
⋅
E
−
1
/
(
d
pca
+
4
)
,
σ
¯
=
1
d
pca
​
∑
j
=
1
d
pca
σ
j
,
h=\bar{\sigma}\cdot E^{-1/(d_{\mathrm{pca}}+4)},\qquad\bar{\sigma}=\frac{1}{d_{\mathrm{pca}}}\sum_{j=1}^{d_{\mathrm{pca}}}\sigma_{j},
(7)
where
σ
j
\sigma_{j}
is the empirical standard deviation of the
j
j
-th PCA dimension. The template for slot
k
k
is the
original
-space feature of the episode with the highest estimated log-density in PCA space:
𝐭
k
=
𝐟
k
(
e
∗
)
,
e
∗
=
arg
⁡
max
e
⁡
p
^
​
(
PCA
​
(
𝐟
k
(
e
)
)
)
.
\mathbf{t}_{k}=\mathbf{f}_{k}^{(e^{*})},\quad e^{*}=\arg\max_{e}\;\hat{p}\,\!\bigl(\mathrm{PCA}(\mathbf{f}_{k}^{(e)})\bigr).
(8)
Geometrically,
e
∗
e^{*}
is the episode whose checkpoint lies closest to the mode of the demonstration cluster, the most
typical
example rather than a potentially non-existent centroid. This mirrors the mode-seeking interpretation of mean-shift clustering
[
23
]
and produces sharper, more discriminative matching targets than a mean template.
All slot templates concatenated into the array and stored in the checkpoint database for live matching.
IV-D
Online Similarity Tracking and State Respawning
During inference, Rewind-IL runs two parallel bookkeeping processes: a per-slot similarity tracker that continuously monitors how close the current robot state is to each offline checkpoint, and a recovery executor that activates when the TIDE criterion fires.
Per-slot cosine similarity:
At each step, a forward hook captures the policy’s intermediate feature vector
𝐟
t
\mathbf{f}_{t}
(using the same extraction procedure as
Eq.
˜
6
. The cosine similarity to each pre-normalised template is computed via a single batched dot product:
s
k
​
(
t
)
=
𝐟
^
t
⋅
𝐭
^
k
,
k
=
1
,
…
,
K
,
s_{k}(t)=\hat{\mathbf{f}}_{t}\cdot\hat{\mathbf{t}}_{k},\qquad k=1,\dots,K,
(9)
where
𝐟
^
t
=
𝐟
t
/
‖
𝐟
t
‖
2
\hat{\mathbf{f}}_{t}=\mathbf{f}_{t}/\|\mathbf{f}_{t}\|_{2}
. When all templates are pre-normalised and stacked as rows of
𝐓
^
∈
ℝ
K
×
d
\hat{\mathbf{T}}\in\mathbb{R}^{K\times d}
, (
9
) reduces to the single matrix-vector product
𝐬
​
(
t
)
=
𝐓
^
​
𝐟
^
t
\mathbf{s}(t)=\hat{\mathbf{T}}\,\hat{\mathbf{f}}_{t}
, making it efficient even for large
K
K
.
Peak detection and action snapshotting:
Each slot
k
k
maintains a running maximum similarity and the action snapshot at which it was achieved:
s
k
max
​
(
t
)
=
max
t
′
≤
t
⁡
s
k
​
(
t
′
)
,
a
k
∗
​
(
t
)
=
a
t
k
∗
,
t
k
∗
=
arg
⁡
max
t
′
≤
t
⁡
s
k
​
(
t
′
)
.
\begin{split}s_{k}^{\max}(t)&=\max_{t^{\prime}\leq t}s_{k}(t^{\prime}),\\
a_{k}^{*}(t)=a_{t^{*}_{k}},&\quad t^{*}_{k}=\arg\max_{t^{\prime}\leq t}s_{k}(t^{\prime}).\end{split}
(10)
Slot
k
k
is declared
peaked
once its similarity has failed to improve for more than
Δ
peak
\Delta_{\mathrm{peak}}
consecutive steps:
peaked
k
​
(
t
)
=
𝟏
​
[
t
−
t
k
∗
>
Δ
peak
]
.
\mathrm{peaked}_{k}(t)=\mathbf{1}\!\bigl[t-t^{*}_{k}>\Delta_{\mathrm{peak}}\bigr].
(11)
Intuitively, a peaked slot means the robot has already passed through (or close to) the corresponding VLM-verified safe state and is now moving away from it. The
latest peaked slot
k
∗
=
arg
⁡
max
k
:
peaked
k
​
(
t
)
⁡
t
k
∗
k^{*}=\arg\max_{k:\,\mathrm{peaked}_{k}(t)}t^{*}_{k}
is the furthest confirmed safe waypoint the robot has traversed, the natural target for respawning. Figure
4
depicts the peaks across a task episode using per-slot cosine similarity.
Recovery and respawning:
When
is
​
_
​
failing
​
(
t
)
=
1
\mathrm{is\_failing}(t)=1
and at least one slot is peaked, Rewind-IL executes the following protocol:
1.
Retrieve.
The recovery action
a
rec
=
a
k
∗
∗
a_{\mathrm{rec}}=a_{k^{*}}^{*}
is fetched from the latest peaked slot
k
∗
k^{*}
. This is the action that was executed when the robot’s feature representation was most similar to the VLM-verified safe template
𝐭
^
k
∗
\hat{\mathbf{t}}_{k^{*}}
.
2.
Respawn.
The robot executes
a
rec
a_{\mathrm{rec}}
to physically steer toward the recovered state.
3.
Reset memory.
The temporal ensembler buffer and the action execution queue are cleared, invalidating stale plans that led to the failure. Slot data is
intentionally preserved
(i.e.,
s
k
max
s_{k}^{\max}
and
a
k
∗
a_{k}^{*}
are not zeroed) so that repeated failures within the same episode consistently respawn.
This design cleanly separates
when
to recover, governed by the CP-calibrated TIDE threshold, from
where
to recover, governed by the offline VLM-verified feature library, and can be viewed as an
implicit manifold projection
: respawning to a VLM-verified checkpoint returns the system to a point on
ℳ
\mathcal{M}
, after which the locally Lipschitz policy resumes reliable execution.
Task
FAIL-Detect
[
12
]
RND
[
24
]
Clustering OOD
Mahalanobis
TIDE (Ours)
TPR
TNR
Acc.
TPR
TNR
Acc.
TPR
TNR
Acc.
TPR
TNR
Acc.
TPR
TNR
Acc.
Pick and Place
1.00
0.57
0.79
1.00
0.93
0.96
0.75
0.50
0.63
1.00
0.69
0.84
1.00
1.00
1.00
Pencil and Notebook
1.00
1.00
1.00
1.00
0.07
0.54
1.00
0.00
0.50
1.00
0.21
0.61
1.00
1.00
1.00
Box and Wrench
0.83
0.64
0.74
0.83
0.93
0.88
1.00
0.50
0.75
0.83
0.07
0.45
1.00
0.93
0.96
Drawers and Hammer
1.00
1.00
1.00
1.00
1.00
1.00
0.17
0.93
0.55
0.33
0.86
0.60
1.00
1.00
1.00
Toolbox and Knife
0.83
1.00
0.92
1.00
0.93
0.96
0.67
0.36
0.51
0.67
0.29
0.48
1.00
1.00
1.00
Folding Towel
1.00
0.08
0.54
0.75
0.33
0.54
0.75
0.50
0.63
1.00
0.00
0.50
0.50
0.92
0.71
Average
0.94
0.72
0.83
0.72
0.46
0.59
0.72
0.47
0.60
0.81
0.35
0.58
0.92
0.98
0.95
TABLE I:
Failure detection performance on six standard ACT tasks. We report TPR (
↑
\uparrow
), TNR (
↑
\uparrow
), and Balanced Accuracy (
↑
\uparrow
). Highlighted columns denote TIDE.
Figure 5
:
Rewind-IL on
Box and Wrench
(lifting the top of the box and placing the wrench inside).
