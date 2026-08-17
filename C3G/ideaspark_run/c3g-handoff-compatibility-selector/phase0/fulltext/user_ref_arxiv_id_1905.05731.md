# user_ref:arxiv_id:1905.05731

paper_id: user_ref:arxiv_id:1905.05731
tier: U
source_used: pdf_arxiv_pymupdf
warning: none

## Intro

Reinforcement Learning (RL) [Sutton and Barto, 1998] has
garnered signiﬁcant attention recently due to its success
in challenging high-dimensional tasks [Mnih et al., 2015;
Lillicrap et al., 2015; Schulman et al., 2015]. Deep Learning
has had a major role in the achievements of RL by enabling
generalization across a large number of states using power-
ful function approximators. Deep learning must however be
complemented by efﬁcient exploration in order to discover
solutions with reasonable sample complexities. Hierarchical
Reinforcement Learning (HRL) is one potential strategy that
mitigates the curse of dimensionality by operating on abstract
state and action spaces. Recent work [Vezhnevets et al., 2017;
Kulkarni et al., 2016a; Bacon et al., 2017] has attempted to
use a hierarchy of controllers, operating in different time-
scales, in order to search large state spaces rapidly.
The options framework [Sutton et al., 1999] is an example
of a hierarchical approach that models temporally extended
Figure 1: An overview of Successor Options Framework
actions or skills. Discovering “good” options can potentially
allow for exploring the state space efﬁciently and transferring
to various similar tasks. However, the discovery of reusable
options is a meticulous task and has not been effectively ad-
dressed. While there are a number of approaches to this prob-
lem, a large fraction of literature revolves around discover-
ing options that navigate to bottleneck states [McGovern and
Barto, 2001; S¸ims¸ek and Barto, 2004; S¸ims¸ek et al., 2005;
Menache et al., 2002]. This work adopts a paradigm, that
fundamentally differs from the idea of identifying bottleneck
states as sub-goals for options. Instead, we attempt to dis-
cover landmark or prototypical states of well-connected re-
gions. We empirically validate that navigating to landmark
states leaves the agent well situated, to navigate the associ-
ated well-connected region consequently. Building on this
intuition, we propose Successor Options, a sub-goal discov-
ery, and intra-option policy learning framework.
Our method does not construct a graph of the state space
explicitly but instead leverages Successor Representations
(SR) [Dayan, 1993], to learn the sub-goals and the associ-
arXiv:1905.05731v1  [cs.LG]  14 May 2019

ated intra-option policies. The SR inherently captures the
temporal structure between states and thus forms a reason-
able proxy for the actual graph. Moreover, Successor Rep-
resentations have been extended to work with function ap-
proximators [Kulkarni et al., 2016b; Barreto et al., 2017], al-
lowing us to implicitly form the graphical structure of any
high-dimensional state space with neural networks.
SRs attempt to assign similar representations to states with
similar future states. Formally, the SR of a state s is a vec-
tor representing the expected discounted visitation counts of
all states in the future, starting from state s. SR varies with
the policy since the expected visitation counts depend on the
policy being executed, to estimate these counts. Since nearby
states are expected to have similar successors, their Successor
Representations are expected to be similar in nature. Hence,
states in a well-connected region in state space will have sim-
ilar SRs (for example, states in a single room in a grid-world
will have very similar SRs). Building on this intuition, one
would like to identify a set of sub-goals for which the corre-
sponding SRs are dissimilar to one another.
Successor Options proceeds as follows. The ﬁrst step in-
volves constructing the SRs of all states. The sub-goals are
then identiﬁed by clustering a large sample (or all) of the
SR vectors and assigning the cluster centers as the various
sub-goals. The cluster centers translate to a set of sub-goals
that have vastly different successor states, meaning different
sub-goals provide access to a different region in state-space.
Once the sub-goals are identiﬁed, a novel pseudo-reward is
used to build options that navigate to each of these sub-goals.
This process relies solely on primitive actions to navigate the
state space when estimating the SRs. However, in large state
spaces, full exploration through primitive actions might not
be possible. To mitigate the same, we propose the Incremen-
tal Successor Options algorithm. This method works in an
iterative fashion where each iteration involves an option dis-
covery step and an SR learning step.
Besides the improved accessibility to any given state in the
state space, Successor Options offer a number of other advan-
tages over existing option discovery methods. While an inter-
mediate clustering step segments the algorithm into distinct
stages (non-differentiability introduced), the step is critical in
many aspects. Firstly, the number of options k is speciﬁed
beforehand which allows the model to adapt by ﬁnding the k
most suited sub-goals. Hence, the algorithm does not require
pruning redundant options from a very large set, unlike other
works [McGovern and Barto, 2001; S¸ims¸ek and Barto, 2009;
Machado et al., 2017a]. Furthermore, the discovered options
are reward agnostic and are hence transferable across multi-
ple tasks. The principal contributions of this paper are as fol-
lows : (i) An automatic option discovery mechanism revolv-
ing around identifying landmark states, (ii) A novel pseudo
reward for learning the intra-option policies that extends to
function approximators (iii) An incremental approach that al-
ternates between exploration and option construction to navi-
gate the state space in tasks with a ﬁxed horizon setup where
primitive actions fail to explore fully.
Figure 2: Successor Representation of state s (marked in red) under
the uniform random policy. The SR vector is projected onto 2D grid
for the purpose of visualization.
2
Preliminaries
Reinforcement Learning deals with sequential decision mak-
ing tasks and considers the interaction of an agent with an
environment. It is traditionally modeled by a Markov De-
cision Process (MDP) [Puterman, 1994], deﬁned by the tu-
ple ⟨S, A, P, ρ′, r, γ⟩, where S deﬁnes the set of states,
A the set of actions, P : S × A →P(S) the transition
function, ρ′ the probability distribution over initial states,
r: S × S′ × A →R the reward function and γ the discount
factor. In the context of optimal control, the objective is to
learn a policy that maximizes the discounted return Rt =
PT
i=t γ(i−t) r(si, si+1, ai), where r(si, si+1, ai) is the re-
ward function.
Q-learning: Q-learning [Watkins and Dayan, 1992] at-
tempts to estimate the optimal action-value function Q∗(s, a).
It exploits the Bellman optimality equation, the repeated ap-
plication of which leads to convergence to Q∗(s, a). The op-
timal value function can be used to behave optimally by se-
lecting action a in every state such that a ∈argmaxa′Q(s, a′)
Q(st, at) ←Q(st, at) + α
h
rt+1+
γ max
a′ Q(st+1, a′) −Q(st, at)
i
(1)
[Mnih et al., 2015] introduce Deep Q-learning, that extends
Q-learning to high dimensional spaces by using a neural net-
work to model Qθ(s, a)
Options and Semi-Markov Decision Processes: Options
[Sutton et al., 1999] provide a framework to model tempo-
rally extended actions. Formally, an option is deﬁned using
the 3-state tuple : ⟨I, β, π⟩, where I ⊆S is the initiation set,
β : S →[0, 1] the termination probabilities for each state and
π : S →P(A) the intra-option policy. This work assumes
that the intra-option policies satisfy the Markov assumption.
Successor Representation: The Successor Representation
(SR) [Dayan, 1993] represents a state s in terms of its succes-
sors. The SR for s is deﬁned as a vector of size |S| with the
ith index equal to the discounted future occupancy for state
si given the agent starts from s. Since the SR captures the
visitation of successor states, it is directly dependent on the
policy π and the transition dynamics p(st+1|st, at). More
concretely, the SR can be written as follows:
ψπ(s, s
′) = Es′∼P,a∼π
" ∞
X
t=0
γtI(st = s
′) | s0 = s
#
(2)

where, I(.) is 1 if its argument is true, else 0 (indicator func-
tion). The SR can be learnt in a temporal difference (TD) like
fashion by writing it in terms of the SR of the next state.
ˆψ(st, :) ←ˆψ(st, :) + α
h
1st + γ[ ˆψ(st+1, :)] −ˆψ(st, :)
i
(3)
Equation 3 is for state samples st, st+1, where ˆψ is the es-
timate of SR being learnt and 1st is a one-hot vector with all
zeros except a 1, at the sth
t
position. Successor Representa-
tions can be naturally extended to the deep setting [Kulkarni
et al., 2016b; Barreto et al., 2017] as follows (note φ(s) is
k-dimensional feature representation of s, and θ is the set of
parameters) :
ψπ(st; θ) = E [φ(st) + γ ψπ(st+1; θ)]
(4)
3
Proposed Method
Successor Options (SR-Options) adopts an approach that at-
tempts to discover options that navigate to states that are rep-
resentatives of well-connected regions. The method holds a
number of advantages which include (i) A robust sub-goal
identiﬁcation step that uses clustering to obtain a set of op-
tions, with no two options being identical. (ii) Learning use-
ful options without an extrinsic reward, but through latent
learning (iii) Using an incremental approach to work in sce-
narios where primitive actions are unable to facilitate the op-
tion discovery process.
3.1
Successor options
Sub-goal discovery: In learning Successor Options, the ﬁrst
step involves learning the SR. The policy used to learn the
SR (πSR) determines a prior over state space. As a result, the
discovered sub-goals will lie in those states which are more
likely to be visited under πSR. Since we do not have any
such preference in our experiments, we stick to the uniform
random policy for πSR in this work.
This is followed by clustering states, based on the learnt
SR (we utilize K-means++ [Arthur and Vassilvitskii, 2007]
for this purpose). Since the SR captures temporally close-by
states efﬁciently, the generated clusters are spread across the
state space, with ea

## Method

Manan Tomar1 , Rahul Ramesh1 and Balaraman Ravindran1
1Indian Institute of Technology Madras
rahul13ramesh@gmail.com, manan.tomar@gmail.com, ravi@cse.iitm.ac.in
Abstract
The options framework in reinforcement learning
models the notion of a skill or a temporally ex-
tended sequence of actions.
The discovery of a
reusable set of skills has typically entailed build-
ing options, that navigate to bottleneck states. This
work adopts a complementary approach, where we
attempt to discover options that navigate to land-
mark states. These states are prototypical represen-
tatives of well-connected regions and can hence ac-
cess the associated region with relative ease. In this
work, we propose Successor Options, which lever-
ages Successor Representations to build a model of
the state space. The intra-option policies are learnt
using a novel pseudo-reward and the model scales
to high-dimensional spaces easily.
Additionally,
we also propose an Incremental Successor Options
model that iterates between constructing Successor
Representations and building options, which is use-
ful when robust Successor Representations cannot
be built solely from primitive actions. We demon-
strate the efﬁcacy of our approach on a collection of
grid-worlds, and on the high-dimensional robotic
control environment of Fetch.
1
