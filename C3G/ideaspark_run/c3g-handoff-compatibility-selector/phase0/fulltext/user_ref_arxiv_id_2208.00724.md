# user_ref:arxiv_id:2208.00724

paper_id: user_ref:arxiv_id:2208.00724
tier: U
source_used: pdf_arxiv_pymupdf
warning: none

## Intro

Reinforcement learning (RL) in industrial control applications such as gas tur-
bine control [17] often requires learning solely from pre-recorded observational
data (called oﬄine or batch RL [9,4,12]) to avoid a potentially unsafe online
exploration. This is especially necessary when simulations of the system are not
available. Since it is diﬃcult to assess the actual quality of the learned policy
in this situation [6,24], Safe Policy Improvement (SPI) [23,14] is an attractive
option. SPI aims to ensure that the learned policy is, with high probability, at
least approximately as good as the behavioral policy given, for example, by a
conventional controller.
In this paper, we review and benchmark current SPI algorithms and divide
them into two classes. Among them, we focus on the class of Soft-SPIBB algo-
rithms [14] and show that they are, contrary to the authors’ claim, not provably
safe. Therefore, we introduce the adaptation Adv-Approx-Soft-SPIBB. We also
develop the heuristic Lower-Approx-Soft-SPIBB, following an idea presented in
Laroche et al. [10]. Additionally, we conduct experiments to test these reﬁned
arXiv:2208.00724v1  [cs.LG]  1 Aug 2022

2
P. Scholl et al.

## Method

our taxonomy of the SPI algorithms is helpful, as the two classes of algorithms
show diﬀerent behavior. In summary, we extend observations from Scholl et al.
[20] in several ways:
– We include a detailed presentation of the competitor SPI algorithms to equip
the reader with an in-depth understanding of various SPI mechanisms and
our taxonomy.
– We present the complete proof of the safety of Adv-Soft-SPIBB with further
adaptations from the one from Nadjahi et al. [14] and discuss the usage
of a tighter error bound (Maurer and Pontil [13]) to strengthen the safety
theorem.
– We test empirically the error bounds of all provably safe algorithms to check
their applicability and identify some limitations, as some algorithms need
huge amounts of data to produce good policies while maintaining a mean-
ingful error bound at the same time.
The code for the algorithms and experiments can be found in the accom-
panying repository.4 The next section introduces the mathematical framework
necessary for the later sections. Section 3 introduces other SPI algorithms, di-
vides them into two classes and explains the most promising ones in more detail.
In Section 4, we present the work done by Nadjahi et al. [14] and show that
their algorithms are not provably safe. In Section 5, we reﬁne the algorithms
of Nadjahi et al. [14] and prove the safety of one of them. Tests against vari-
ous competitors on two benchmarks are described in Section 6. The test for the
usefulness of the safety guarantees is discussed in Section 7.
2
Mathematical Framework
The control problem we want to tackle with reinforcement learning consists of an
agent and an environment, modeled as a ﬁnite Markov Decision Process (MDP).
A ﬁnite MDP M ∗is represented by the tuple M ∗= (S, A, P ∗, R∗, γ), where S
is the ﬁnite state space, A the ﬁnite action space, P ∗the unknown transition
probabilities, R∗the unknown stochastic reward function, the absolute value of
which is assumed to be bounded by Rmax, and 0 ≤γ < 1 is the discount factor.
The agent chooses action a ∈A with probability π(a|s) in state s ∈S,
where π is the policy controlling the agent. The return at time t is deﬁned
as the discounted sum of rewards Gt = PT
i=t γi−tR∗(si, ai), with T the time
of termination of the MDP. As the reward function is bounded the return is
bounded as well, since |Gt| ≤Rmax
1−γ . So, let Gmax be a bound on the absolute
value of the return. The goal is to ﬁnd a policy π which optimizes the expected
return, i.e., the state-value function V π
M ∗(s) = Eπ[Gt|St = s] for the initial state
s ∈S. Similarly, the action-value function is deﬁned as Qπ
M ∗(s, a) = Eπ[Gt|St =
s, At = a].
4 https://github.com/Philipp238/Safe-Policy-Improvement-Approaches-on-Discrete-Markov-Decision-Proces

Safe Policy Improvement Approaches and their Limitations
3
Given data D = (sj, aj, rj, s′
j)j=1,...,n collected by the baseline policy πb, let
ND(s, a) denote the number of visits of the state-action pair (s, a) in D and
ˆ
M = (S, A, ˆP, ˆR, γ) the Maximum Likelihood Estimator (MLE) of M ∗where
ˆP(s′|s, a) =
P
(sj=s,aj=a,rj,s′
j=s′)∈D 1
ND(s, a)
and ˆR(s, a) =
P
(sj=s,aj=a,rj,s′
j)∈D rj
ND(s, a)
.
(1)
3
