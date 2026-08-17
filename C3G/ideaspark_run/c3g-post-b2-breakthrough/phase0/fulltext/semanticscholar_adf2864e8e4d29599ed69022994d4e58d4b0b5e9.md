# Phase-Conditioned Imitation Learning with Autonomous Failure Recovery for Robust Deformable Object Manipulation

paper_id: semanticscholar:adf2864e8e4d29599ed69022994d4e58d4b0b5e9
tier: T2
source_used: html_arxiv
warning: none

## Intro

Deformable object manipulation (DOM), such as manipulating cables and garments, poses challenges in robotics due to the infinite degrees of freedom (DoFs), severe self-occlusion, and complex nonlinear contact dynamics. These characteristics make it extremely difficult to establish accurate analytical models required by traditional control methods.
Consequently, automation in DOM-related scenarios, ranging from household tasks such as laundry and healthcare assistance to labor-intensive procedures in the garment industry, remains limited.
To address the challenges of explicit modeling, data-driven approaches have emerged as promising alternatives.
Reinforcement Learning (RL)
[
1
]
has demonstrated the capability to discover manipulation policies through interaction. 
However, Imitation Learning (IL) offers superior sample efficiency for long-horizon tasks by learning directly from human demonstration.
Figure 1:
Failure recovery architecture: a phase detector controlling the task process, a phase conditioned policy generating the deterministic behaviors, and a hybrid impedance controller guaranteeing the dynamic adaptivity.
Given human-recorded datasets, IL enables robots to acquire complex manipulation skills directly from demonstrations. Prominent methods include Action Chunking with Transformers (ACT)
[
2
]
and Diffusion Policy (DP)
[
3
]
.
However, these approaches typically rely on a Markovian assumption at inference, mapping current observations directly to future actions.
This formulation encounters a critical challenge in long-horizon tasks: state aliasing.
As illustrated in Fig.
1
, distinct task stages (e.g., the normal insertion phase (Phase 1) and the failure recovery phase (Phase 9)) may exhibit visually similar states yet require opposing action trajectories (e.g., pushing forward vs. retreating).
Similarly, reversible tasks such as hanging and taking off a garment share similar spatial configurations but require opposite execution directions.
When trained on data containing such aliased states, the policy learns a mixture of contradictory actions for similar observations, resulting in averaged or oscillatory behavior.
This is not a problem of insufficient data, but a structural ambiguity that requires explicit conditioning to resolve.
Recent works such as Robot. Transformer (RT-1)
[
4
]
and the Diffusion Transformer Policy (DiT)
[
5
]
employ natural language via Feature-wise Linear Modulation (FiLM)
[
6
]
layers to modulate the visual backbone for multi-task action generation.
However, language-based conditioning requires massive datasets and introduces ambiguity, leading to unpredictable robot behaviors that are unacceptable in contact-rich manipulation.
For stage-aware execution, Stage-Conditioned Imitation Learning (SCIL)
[
7
]
trains independent per-stage policies switched by a visual observer.
This avoids aliasing within each policy but prevents cross-stage knowledge sharing and scales poorly with the number of stages.
To address these limitations, we inject the phase into the ACT encoder via FiLM, enabling a single unified policy to produce phase-specific behaviors while sharing learned action dynamics across all phases.
Drawing inspiration from human apprenticeship, in which instructors demonstrate not only nominal procedures but also how to correct errors, we explicitly incorporate failure-recovery phases into policy training to enhance robustness at execution time. A closed-loop hierarchical control architecture is proposed for failure recovery. It is controlled by a phase predictor that fuses force, pose, and visual feedback to estimate the current phase in real time, guiding the policy through both nominal and recovery trajectories.
Incorporating force feedback further strengthens the predictor’s ability to detect contact failures, such as snagging, that are visually indistinguishable from successful execution due to state aliasing.
The system is further completed by a hybrid impedance controller
[
8
]
for compliant execution and a bilateral haptic teleoperation interface for collecting force-aware demonstrations.
The contribution of this article is summarized as follows:
•
A phase-conditioned imitation learning architecture that injects phase as an explicit dynamics prior into the ACT encoder via FiLM. Unlike token-level conditioning, this mechanism enforces phase-specific feature extraction, resolving the visual state aliasing even when trained on multi-task data with contradictory action trajectories.
•
A closed-loop failure recovery mechanism driven by a multi-modal phase predictor. By fusing force, pose, and visual feedback, the system can autonomously detect visually ambiguous physical contact failures (e.g., snagging) and trigger recovery policies, thereby achieving execution-time robustness.
•
An integrated mechatronic system with a hybrid impedance controller and bilateral haptic teleoperation for compliant execution and force-aware data collection.
The rest of this article is organized as follows. Section
II
shows the related works. Section
III
introduces the proposed architecture, which comprises a phase-conditioned ACT policy, a phase prediction network, a hybrid impedance controller, and haptic feedback teleoperation. Experimental results are shown in Section
IV
. Finally, we will give a conclusion and discussion in
V
.

## Method

Standard imitation learning acquires a policy
π
​
(
a
t
|
o
t
)
\pi(a_{t}|o_{t})
that maps an observation
o
t
o_{t}
directly to an action
a
t
a_{t}
.
In long-horizon tasks, however, state aliasing causes distinct phases
p
p
to share similar observations while requiring contradictory actions
a
t
∗
​
(
p
)
a_{t}^{*}(p)
.
Without explicit phase information, the policy implicitly learns a mixture
π
​
(
a
t
|
o
t
)
=
∑
p
P
​
(
p
|
o
t
)
​
π
​
(
a
t
|
o
t
,
p
)
\pi(a_{t}|o_{t})=\sum_{p}P(p|o_{t})\,\pi(a_{t}|o_{t},p)
, whose competing modes produce averaged or oscillatory behavior at aliased states.
To resolve this, we decompose the policy into a phase-conditioned component
π
θ
​
(
a
t
|
o
t
,
p
)
\pi_{\theta}(a_{t}|o_{t},p)
and a multi-modal phase predictor
P
ϕ
​
(
p
|
o
t
)
P_{\phi}(p|o_{t})
,
forming a closed-loop system for autonomous failure detection and recovery.
As shown in Fig.
2
, the architecture comprises three layers:
a
middle layer
(Sec.
III-A
) that realizes
π
θ
\pi_{\theta}
via FiLM-conditioned ACT, producing unambiguous behavior even under multi-task training;
a
top layer
(Sec.
III-B
) where
P
ϕ
P_{\phi}
fuses visual, force, and pose feedback to monitor task progress and trigger recovery phases as a dynamic finite-state machine; and
a
bottom layer
(Sec.
III-C
) implementing hybrid impedance control for compliant execution.
A bilateral haptic teleoperation system (Sec.
III-D
) is additionally used to collect force-aware demonstrations.
III-A
Middle Layer: Phase Conditioned Hierarchical ACT
A key design decision is how the phase condition
p
p
modulates the policy.
A straightforward approach is to inject
p
p
as an additional input token to the transformer encoder.
However, since the encoder processes over 1200 visual tokens from four camera views,
a single phase token is easily diluted during self-attention and exerts minimal influence on feature extraction, which we confirm empirically in Sec.
IV-D
3
.
Instead, we adopt FiLM, which applies affine transformations directly to the layer normalization and MLP outputs within every encoder layer.
This multiplicative mechanism ensures that the phase condition modulates every intermediate representation, making it impossible for the encoder to ignore.
We apply FiLM to the encoder rather than the decoder for two reasons.
First, state aliasing originates at the perceptual level.
And visually similar inputs must be mapped to distinct feature representations prior to action generation.
Second, keeping the decoder phase-agnostic encourages it to learn shared low-level action dynamics across phases and tasks, such as reaching, inserting, and retreating.
This improves data efficiency when demonstration data are limited.
Figure 3:
Hybrid impedance controller.
The model processes four RGB images through a shared ResNet-18 backbone.
The resulting feature maps are flattened into
(
4
​
H
′
​
W
′
)
×
d
model
(4H^{{}^{\prime}}W^{{}^{\prime}})\times d_{\text{model}}
tokens,
augmented with 2D sinusoidal positional embeddings.
The dual-arm end-effector poses (
ℝ
20
\mathbb{R}^{20}
, using 6D rotation
[
20
]
) and wrenches (
ℝ
12
\mathbb{R}^{12}
) are each projected to
d
model
d_{\text{model}}
via linear layers.
The phase label is mapped through a learned embedding.
All tokens are concatenated into a
(
4
​
H
′
​
W
′
+
4
)
×
d
model
(4H^{\prime}W^{\prime}+4)\times d_{\text{model}}
sequence and fed into the transformer encoder, where FiLM modulates each layer as described above.
A Conditional Variational Autoencoder (CVAE) encoder produces the style variable
z
z
.
During training, it encodes the ground-truth action sequence to learn a latent distribution.
In inference,
z
z
is set to the prior mean for deterministic decoding.


The decoder follows the standard ACT architecture
[
2
]
.
Fixed positional queries attend to encoder outputs via cross-attention.
The output is projected to action chunks of horizon
N
h
N_{h}
:
a
t
=
[
a
t
,
L
⊤
,
a
t
,
R
⊤
]
⊤
∈
ℝ
20
a_{t}=[a_{t,L}^{\top},a_{t,R}^{\top}]^{\top}\in\mathbb{R}^{20}
,
where each arm’s action comprises position (
ℝ
3
\mathbb{R}^{3}
), 6D orientation (
ℝ
6
\mathbb{R}^{6}
),
and gripper command (
ℝ
1
\mathbb{R}^{1}
).
III-B
Top Layer: Phase Prediction and Failure Recovery
Figure 4:
The system overview with haptic feedback teleoperation.
The phase-conditioned policy generates deterministic behavior given a specific phase.
In deployment, however, the phase must be estimated in real time.
By feeding the predictor’s output back into the policy to condition it,
we construct a closed-loop mechanism: the phase predictor monitors task progress, detects failures, and outputs the corresponding recovery phase to redirect the policy.
Once recovery succeeds, the predictor reverts to the normal phase and resumes nominal execution.
The accuracy of failure detection is critical to this loop.
In contact-rich DOM, the most common failure modes, such as snagging and jamming, are visually ambiguous.
Occlusion can make a failed insertion appear nearly identical to a successful one in the camera view.
However, these failures produce distinct signatures in the force domain, such as spikes or sustained abnormal forces.
Involving force feedback in the phase predictor, therefore compensates for the inherent limitation of vision-only detection.
The phase predictor shares the frozen image backbone and pose/wrench projection layers from the trained ACT policy.
Each camera’s feature map is reduced to
1
×
d
model
1\times d_{\text{model}}
via global average pooling (GAP).
The dual-arm poses and wrenches are each projected to
1
×
d
model
1\times d_{\text{model}}
as in the policy network.
A Task ID embedding is additionally injected to constrain the prediction search space, since phases such as ‘starting to hang‘ and ‘finishing takeoff‘ share similar visual configurations.
All tokens are concatenated into a
1
×
7
​
d
model
1\times 7d_{\text{model}}
feature vector, which an MLP maps to phase logits followed by softmax.
During phase transitions, the behaviors of adjacent phases may differ substantially.
We therefore reset the ACT temporal ensembler
[
2
]
at each transition and apply a 1-second low-pass filter to suppress spurious phase switches.
For training, we use the full demonstration dataset for the conditioned-ACT policy and additionally collect static-scene samples to improve detection of both nominal and failure phases.
III-C
Bottom Layer: Hybrid Impedance Controller
The policy predicts a target EE pose
𝒙
p
​
r
​
e
​
d
\bm{x}_{pred}
at 15 Hz based on the observed pose
𝒙
o
​
b
​
s
\bm{x}_{obs}
.
Rather than executing
𝒙
p
​
r
​
e
​
d
\bm{x}_{pred}
directly, we employ a hybrid impedance controller (Fig.
3
) that combines two command streams.
The first interpolates
𝒙
p
​
r
​
e
​
d
\bm{x}_{pred}
into a high-frequency smooth trajectory
𝒙
i
​
n
​
t
​
p
\bm{x}_{intp}
.
The second computes an incremental command
Δ
​
𝒙
i
​
c
​
n
​
c
=
𝒙
p
​
r
​
e
​
d
−
𝒙
o
​
b
​
s
\Delta\bm{x}_{icnc}=\bm{x}_{pred}-\bm{x}_{obs}
and adds it to the current pose
𝒙
\bm{x}
to form
𝒙
i
​
n
​
c
\bm{x}_{inc}
.
Two parameters
α
\alpha
and
β
\beta
blend these streams, inducing behavior similar to implicit force control.
We refer to this scheme as an Incremental Impedance Controller (Inc-IC)
[
8
]
.
The parameter
β
\beta
switches the control mode based on the gripper state.
When the gripper is closed, the robot is assumed to be in contact with the object, and a force-oriented mode is enabled to facilitate compliant interaction.
When the gripper is open, the controller reverts to pure impedance control to maintain system stability and prevent drift from fluctuating contact forces.
Both command streams are executed through an impedance controller with gravity compensation
[
21
]
, designed for position/velocity interface industrial robots
[
22
]
.
Figure 5:
Upper: Sequence of the nominal hanging task. The process is decomposed into: (Phase 0-1) Collaborative insertion of the left collar; (Phase 2) Right collar insertion; (Phase 3) Lifting and centering; and (Phase 4) Final alignment and release.
Bottom: Sequence of nominal taking-off task. The robot sequentially grasps and drags the right sleeve (Phase 5) and the left sleeve (Phase 6) to remove the garment, then returns to the home position (Phase 7).
III-D
Haptic Feedback Teleoperation System
The teleoperation system reuses the impedance controller from Sec.
III-C
to ensure compliant interaction during data collection.
Bilateral haptic feedback is provided via the Meta Quest Pro controller: real-time force sensor readings are mapped to vibration with coupled amplitude and frequency
[
23
]
, enabling the operator to perceive contact states that are visually ambiguous due to occlusion.
This ensures the collected demonstrations implicitly encode force-compliance strategies critical for contact-rich manipulation.
