# user_ref:arxiv_id:2305.02807

paper_id: user_ref:arxiv_id:2305.02807
tier: U
source_used: pdf_arxiv_pymupdf
warning: none

## Intro

Robots that are used in domestic environments require
manipulation skills to perform various manipulation tasks
[1]. Considering a kitchen environment, a robot can be
assigned to cook various recipes such as soup or a cake.
Primitive or compound motor skills such as stirring and
pouring are needed to make these recipes. Existing learning

## Method

also crucial to ensure that these skills are executed safely.
However, even well-designed skills are prone to fail in the
real world due to wrong assumptions, perceptual errors, or
changing environmental conditions [4]. These may threaten
the integrity of the workspace. For example, a robot stirring
soup may spill the soup or slide the pan out of the stove
which can be harmful to the people nearby, its workspace,
and itself. Therefore, the capability of the robot should
not be limited to performing manipulation skills only, they
also need to monitor/detect potential failures and prevent
them for safety. For that purpose, we propose learning
failure prevention skills augmenting the safety of robotic
manipulation.
Manipulation skills are often considered closed-loop sen-
sorimotor control systems for robots to complete various
tasks. With recent developments in reinforcement learning
This work is supported by a grant from the Scientiﬁc and Technological
Research Council of Turkey (TUBITAK), Grant No. 119E-436.
1Artiﬁcial Intelligence and Robotics Laboratory, Faculty of Computer
and Informatics Engineering, Istanbul Technical University, Maslak, Turkey
{akab, sariel}@itu.edu.tr
2School of Information Technology, Center for Applied Intelligent Sys-
tems Research, Halmstad University, Halmstad, Sweden
Fig. 1: A sample base skill, stir, may have been learned without
taking into safety concerns. To make it safer, failure prevention
skills are added in the library, and selected when needed.
(RL), even though robots can learn and use manipulation
skills effectively for a limited number of objectives, they
struggle when the number of objectives increases due to the
curse of dimensionality. Therefore, RL-based skill learning
rather focuses on achieving a given task without considering
potential failures. Safe reinforcement learning approaches
[5]–[8] apply learning to satisfy the goal while keeping the
execution safe by estimating the risk. These approaches have
the intention to prevent failures by learning to avoid unsafe
states, however, they do not respond to scenarios with several
failures as in unstructured environments. A previous work
[9] addresses this issue but with a limited number of failures.
In summary, even though robots have better accuracy and
persistence in manipulation tasks, humans surpass robots in
detecting and preventing failures. Arguably, an optimal skill
policy can complete the task without failures, however, it
will be limited to the known failures which are experienced
during training. For a novel failure, the previous skill would
become obsolete and should be learned again.
Representing a skill as smaller skills combined with a
hierarchy
[10]–[12] beneﬁts from reduced complexity of
the goal for optimal skill learning. While such skills can be
predeﬁned, it is also possible to learn smaller skills incre-
mentally
[13], [14]. Even though hierarchical approaches
focus on learning several skills none of the learned skills
does not have an explicit focus on ensuring the safety of
the execution. For that purpose, the safety and the goal
can be considered as two different objectives, and learning
safe and robust skills can be expressed as a multi-objective
reinforcement learning problem by decomposing the reward.
Separating rewards and punishments can effectively perform
both the task and failure prevention (contextual inhibition and
spontaneous recovery) [15]. In the context of multi-objective
reinforcement learning, positive rewards (reward) can be
used to learn how to complete the task(main objective),
whereas negative rewards (risk) can be introduced to avoid
arXiv:2305.02807v1  [cs.RO]  4 May 2023

potential failures(safety objective). Many recent works [16]–
[20] decompose the reward to learn to achieve the goal safely
but they only respond to a single failure type. It can make a
crucial difference to balance both rewards and risks whereas
several objectives would result in suboptimal results for each
objective. Especially, failures and their consequences are
not limited and can vary in a dynamic scene, therefore, an
increased number of objectives can make the multi-objective
reinforcement learning problem unfeasible.
To address these problems, we propose a modular method
where base skills are augmented by failure prevention skills,
enhancing their safety. We group skills in the skill library into
two categories according to their purposes: base skills and
failure prevention skills. Skills with the purpose of reaching a
goal to complete a task are deﬁned as base skills (i.e., stirring
or pouring). Skills with the purpose of preventing failures
deﬁne failure prevention skills (such as prevention of sliding,
overturning, or spilling). The latter are more reusable skills
for augmenting different base skills. The proposed method
has a hierarchy between skills and skill selection. The lower
level of the hierarchy is a skill library which is composed of
base skills and failure prevention skills. For each potential
failure, a risk estimation model is deﬁned to estimate the
risk of the failure happen in-near future. Note that for the
sake of simplicity, autonomous detection and identiﬁcation
of failures [4] is out of the scope of this work. Failure
prevention skills are learned and added to the skill library
for preventing potential failures. The higher level in the
hierarchy rather involves a skill selection policy, triggering
the optimal skill from the skill library to safely accomplish
the task. Figure 1 illustrates this concept.
In the case of detecting a novel failure, the proposed
method can easily be revised by only learning a novel failure
prevention skill that mitigates this particular new failure type.
Therefore, it becomes easier to adapt to new environmental
conditions where novel failures could be encountered.
The proposed method is evaluated in a simulated en-
vironment and the skill library formed in the simulated
environment is transferred to a real environment for real
world evaluation. To the best of our knowledge, this is the
ﬁrst study that addresses learning reusable failure prevention
skills to enable failure precautions into a skill library.
A. Contibutions
Our main contributions are as follows:
• the formulation and implementation of a modular and
hierarchical method for safe robot manipulation;
• enabling learning reusable failure prevention skills as
precautionary switching policies in a skill library for
safe manipulation;
• adapting to novel failures and augmenting incremen-
tally;
• real-world applicability by effective safety precautions
in the physical world.
II. LEARNING FAILURE PREVENTION SKILLS FOR SAFE
ROBOT MANIPULATION
Cognitive robots are equipped with either hand-coded or
learned motor skills to achieve a given task. Even though
these skills work well for controlled environments, in un-
structured environments, their outcomes are not always as
expected, and even worse, undesired/unsafe situations may
occur due to failures in changing situations. To ensure safety,
it is crucial for the robot to anticipate potential failures before
they occur, and to prevent them if possible. In this work, we
address this problem and formulate it as augmenting base
robot skills with appropriate precautions to make them safer
without changing them.
Fig. 2: Hierarchical Failure Prevention Model
We deﬁne a base skill, πb, as a motor skill to achieve
either a primitive or a compound action (e.g., pick and place
objects, pour liquids, stir a bowl of ingredients, etc.). During
performing this skill in a setting different than the trained
one, failures are inevitable due to either wrong assumptions
or unanticipated situations. The probability of a failure to
occur is deﬁned as a risk, (ρk, in the range from 0 and 1). The
safety of the execution of πb can be monitored by continually
checking the occurrence of a ﬁnite set of risks: {ρ0, ...ρn}
which can be designed previously or discovered online. The
main problem that we address in this study asks; when the
execution of a base skill πb increases the risk of a failure (ρk),
to learn and activate necessary skills that enable transition to
a safe state. We call this type of a complementary skill as
failure prevention skill πpk that is responsible for reducing a
corresponding risk. Note that, these failure prevention skills
are generic skills that can be used to augment different
base skills. Therefore, the problem asks for learning these
failure prevention skills, and taking over control of these
skills (πp0, ..., πpn) when necessary during the execution of
the base skill such that the whole execution is safe. Thus, a
dynamic chain of skills (i.e., a linear sequence of the base
skill and the failure prevention skills in different orders or by
different selections) are executed based on the circumstances
of the world. This problem also asks for effective and
efﬁcient selection of the prevention skills during execution.

The skill library L of the robot includes both the base
skills and failure prevention skills (Equation 1). L can be
gradually built by adding novel skills online. Each learned
skill extends the skill library to make it robust against each
failure type that is observed.
L = {πb0, ..., πbm} ∪{πp0, ..., πpn}
(1)
In our solution to this problem, augmentation of a base
skill πb with safety precautions is done in three steps;
observing failures and obtaining risk estimation models,
learning failure prevention skills, and learning to select which
skill to execute. In the ﬁrst step, a failure is observed during
the execution of the base skill πb. In the second step, a
corresponding novel failure prevention skill πk is learned. In
the third step, a skill selection policy πΩis used to select a
skill from L using the estimated risk models. The resulting
model is depicted in Figure 2. The following subsections
describe this process in detail.
A. Learning a Base Skill
A base skill πb can be hand-coded by an expert or
learned by optimizing models such as Markov Decision Pro-
cess (MDP) and Dynamic Movement Primitives (DMP) [21]
using reinforcement learning (RL) or learning from demon-
stration (LfD). However, these models may not work as well
as desired when the robot is exposed to reality as unexpected
failures are likely in different settings other than the trained
one. Therefore, a learned skill needs to be adapted to changes
that occur in the environment. However, this adaptation may
degrade the effectiveness of actual task performance (i.e.,
base skill) for the sake of adapting to changes. Therefore, we
propose to augment the base skill to make it safer without
changing it. This also ensures a more reusable solution to be
used as a library of skills that can be used to augment other
base skills as well.
B. Risk Estimation Models
A risk ρn is a binary safety estimate (safe - risky) against
a failure, and presents the probability of a failure to occur
in the near-future. In order to continue the execution safely,
failure prevention decisions should be given based on risk
estimations in real time.
Since the failure detection is not the main focus of this
work, we use a rule-based risk estimation model which is
expressed as a ﬁnite state machine ρn = FSM (χn, κn
a, κn
d)
as illustrated in Figure 3. A risk ρn uses an observable
parameter χn from the environment, and evaluates the risk
using the activation threshold κn
a and the deactivation thresh-
old κn
d where κn
a ̸= κn
d. A safe state is transitioned to a risky
state if χn is observed to be larger than κn
a . A risky state
is transitioned to a safe state if χn is observed to be smaller
Fig. 3: Safe - Risky transition model
than κn
d. The interval between κn
a and κn
d prevents undesired
ﬂuctuations between states when the observed parameter is
close to thresholds.
C. Learning Failure Prevention Skills
In our method, a failure prevention skill is modelled with
MDP and learned to prevent a risky situation. The reward of
a failure prevention skill is determined by the corresponding
risk estimation as given in Equation 2. Since risk estimations
are binary, the reward is sparse. During the training, the
failure prevention skill policy is optimized to maximize the
reward as it minimizes the risk.
Rrisk = 1 −ρrisk
(2)
Risky states are expected to be observed occasionally. To
learn to prevent risky states, the robot should observe these
cases quite often. However, this is not the case if it is
not intended. In order to improve the sample efﬁciency of
learning a failure prevention skill policy, the robot should
be able to experience risky states more often. For that
purpose, speciﬁc procedures are designed to create different
failure situations. Therefore the robot uses these procedures
to create a situation with a risk. Then the robot will be able
to experience sequences of actions from risky situations to
safety and learn an optimal policy that prevents failures.
D. Skill Selection
Once the skill library L is formed, the robot can execute
the task safely with a skill selection policy πΩthat arbitrates
over all skills in L. πΩachieves this selection in a hierarchi-
cal fashion (See Figure 2). πΩselects a skill from L using
risk estimations {ρ0...ρn}, thus, it is expected to select an
appropriate failure prevention skill to reduce a risk to prevent
any catastrophic situations before they occur, and select the
base skill when appropriate to complete the task.
We use a rule-based mapping from risk estimations to
skills in L to form the skill selection policy πΩ. With πΩ,
the robot executes the base skill πb in a state without any
risk. With the observation of a risk ρk, the corresponding
failure prevention skill πpk is selected to reduce the risk
ρk. Upon detection of multiple risks, predeﬁned priorities
between failure prevention skills determine which skill to
be executed ﬁrst. Priorities are determined by the impact of
the failure on the manipulation’s safety reliability. Note that
in risks are sorted from most important to least important,
therefore, the failure prevention skill corresponding to the
risk with the greatest index is selected ﬁrst.
III. EMPIRICAL EVALUATION OF AUGMENTING STIR
SKILL
In this section, we present our case study on a continuous
stirring task. To accomplish this task, a Baxter humanoid
robot uses a spoon to stir particles in a bowl. The goal
is for the robot to move particles in the bowl for a given
time. During the nominal execution of the stirring skill,
one natural failure is observed: spilling the particles from
the bowl. For different objects, environments, and/or control

conditions two additional failures might occur in our setup,
sliding the bowl and overturning the bowl. Failure prevention
skills are learned and used to augment the stir skill for the
safety of the execution.
(a)
(b)
Fig. 4: Experimental setups. (a) Real (b) Simulated Environment.
In the real world environment, a Baxter humanoid robot
with a spoon attached to its gripper is situated in front
of a table. A bowl (r = 8cm, h = 8cm) is placed on
the table, and several white-colored, sphere-shaped particles
(r =1±0.5 cm) are placed in the bowl. In front of the table,
a Kinect One RGBD sensor is placed to track the bowl
and the particles. The real environment is shown in Figure
4a. The simulated environment is created using CoppeliaSim
[22] and designed similar to the real environment. 40 sphere-
shaped particles are placed in the bowl. The number of the
particles is experimentally determined, and the best number
is selected according to the competence to observe the
mentioned failures. During the simulated experiments, red
and blue colors are used for the particles to observe the
performance of the robot on the stirring task with the human
eye. The simulated environment is shown in Figure 4b.
In the simulated environment, two setups are used to
obtain optimal skill policies; the ﬁxed bowl setup and the
unrestricted setup. The ﬁxed bowl setup restricts the effect
of forces from the robot to apply on the bowl, resulting
bowl to keep its position and orientation. Therefore, the robot
focuses on the goal without considering failures related to the
bowl pose. Then, the unrestricted setup is used for learning
failure prevention skills for previously unconsidered failures.
Forces acting on the bowl result in failures such as sliding
and overturning.
First, we present our method in the simulated environment.
Details of learning the stir base skill, forming risk estimation
models, and learning failure prevention skills are given in
Section III-A, Section III-B, and Section III-C respectively.
The skill selection among these skills and the evaluation of
the proposed method that uses these skills is given in Section
III-D. Then, the learned skills are transferred into the real
environment, and the proposed method is evaluated in the
real world; whose results are presented in Section III-E. The
additional materials and videos of both simulated and real
robot are available1.
A. Learning Stir Base Skill
We use the stir skill as the base skill in our study. With
the stir base skill, the robot uses a spoon to continuously stir
the particles inside a bowl without considering any potential
failures. Therefore the fundamental goal of the stir base skill
is to move particles as much as possible. By focusing on only
one objective while omitting potential failures, we reduce
the problem from multi-objective learning to single-objective
learning, making the learning more straightforward.
In this work, we formulate the skill learning problem as an
MDP with a tuple: ⟨S, A, T, R, γ⟩where st ∈S is a contin-
uous state, at ∈A is a continuous action, T(st+1|st, at) is
transition probability, R(st, at, st+1) is the reward and γ is
the discount factor. In continuous state/action environments,
Deep Deterministic Policy Gradients (DDPG) [23] is one
of the most prominent approaches for skill learning. With
DDPG, a skill is denoted by two policies; an actor policy
π and a critic policy Q. The actor policy π maps states
st ∈S to actions at ∈A in a continuous domain, and
the critic policy Q estimates values of state-action st −at
pairs. For exploration, a noise ν from an Ornstein-Uhlenbeck
[24] process is used. Acting according to at results in a
transition to state st+1, thus, the robot obtains a reward
rt ∈R depending on the task to learn. Transitions (st, at,
st+1, rt) are collected into an experience replay memory, and
they are used for the optimization of the target actor and the
target critic policies. Actor and critic policies are updated
with target policies periodically.
The stir skill policy πb is learned as the base policy in
the simulated environment. The policy has been optimized
by formulating the execution as an MDP with the following
state and action spaces:
Sstir = [x, φ]
A = [∆x]
(3)
where Sstir is composed of the position of the spoon relative
to the bowl (x) and the phase(φ) of the execution, and
A is composed of the displacement of the position of the
spoon (∆x). Parameters in the state and the action spaces are
selected as their relevance to the problem and for simplicity,
positions are represented with 2D coordinates of the plane
parallel to the table. x is the Cartesian positions between
[−η, η] where η is the safety perimeter for the robot to
operate within the allowed range. φ is the phase value
representing the relative time of the execution, making the
system time-variant. Using φ adds a temporal aspect to the
skill, and we experimentally found it useful for periodic
movements such as stir skill. It is a value between [0, φmax],
and updated after each movement decision with φstep using:
φ = (φ + φstep) mod φmax
(4)
Stir base skill is expected to reﬂect the essence of stirring
without safety concerns, reducing the complexity of the
1https://air.cs.itu.edu.tr/projects/tubitak-119e436.html

problem. Therefore, an optimal stir base skill policy that
focuses speciﬁcally on stirring is obtained with ﬁxed bowl
setup. S
