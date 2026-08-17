# Tangent-Orbit Lifting for Frozen-Policy Robot Recovery

**Method.** Tangent-Orbit Lifting (TOL)

## Motivation
**Problem framing.** The structural problem is not merely insufficient stochastic diversity. On the difficult restored states where C3G fails, repeated decoding can remain inside one tolerance-stable physical transition class, so multiplying seeds does not enlarge the set of task-relevant outcomes. The frozen policy may nevertheless encode a useful local response to counterfactual scene changes through its visual conditioning interface; ordinary sampling never measures or extrapolates that response.

Closest recovery work changes a different part of the system. RecoveryChaining (semanticscholar:4c590291dbbefa850d56864639a8fa4d2ada7b8b) learns local recovery policies, RACER (semanticscholar:8a340822717cb795e448631529d2fefbc588809c) turns perturbation corrections into supervision, MoE-DP (semanticscholar:256d0ee85480fbece495fa5b67501b7c9eb3ef57) retrains phase-specialized experts, and PALM (openalex:W7124117795) learns affordance and progress representations. The unresolved instance is stricter: pi0.5, its weights, and its decoder remain fixed, and the only permissible lever is a small set of physically meaningful counterfactual queries at the same restored state. The question is whether those queries expose a task-aligned action tangent that can lift the executable support beyond the seed-sampled C3G set.

**Why now.** The gap is timely because recent systems have made the missing ingredients explicit but continue to learn them: MoE-DP (semanticscholar:256d0ee85480fbece495fa5b67501b7c9eb3ef57, 2025-11) specializes generation by phase, PALM (openalex:W7124117795, 2026) learns interaction affordances and progress, TCoT (semanticscholar:3e70433fec5209000598761c3d246acf4d82dc15, 2026) introduces intermediate recovery reasoning, and MIRTH (openalex:W7166870768, 2026-01) develops temporal latent planning. In parallel, frozen pi0.5 and deterministic state restoration in MuJoCo/LIBERO make matched counterfactual policy queries and exact replay available without a new training corpus. That combination permits a controlled test of whether recovery structure already exists in the frozen conditioning response and only needs to be exposed geometrically.

**Why prior work stopped.**
- `semanticscholar:4c590291dbbefa850d56864639a8fa4d2ada7b8b` (IEEE/RJS International Conference on Intelligent RObots and Systems 2024): RecoveryChaining learned primitive local recovery actions from simulator rollouts and chained them to a terminal nominal controller.
  - _Did not do_: It did not extract and directly execute an H-step recovery direction from paired queries to an unchanged vision-language-action policy.
  - _Structural reason_: Its formulation treated sparse-reward recovery as a policy-learning and option-handoff problem rather than as hidden executable support in a frozen policy's conditioning response.
- `semanticscholar:8a340822717cb795e448631529d2fefbc588809c` (IEEE International Conference on Robotics and Automation 2024): RACER generated perturbation-induced corrections with rich language and used them as supervised data for a learned failure-recovery policy.
  - _Did not do_: It did not preserve the actor unchanged and convert same-seed symmetric perturbation responses into action chunks executed at inference time.
  - _Structural reason_: Its perturbations were designed to manufacture training supervision, so it lacked an inference-time finite-difference basis and a measurement of productive frozen-policy support.
- `semanticscholar:256d0ee85480fbece495fa5b67501b7c9eb3ef57` (arXiv 2025-11): MoE-DP decomposed long-horizon manipulation into phase-specialized diffusion-policy experts with a learned router for disturbances and recovery.
  - _Did not do_: It did not test whether a single frozen generator could acquire new recovery candidates by extrapolating its response to structured visual counterfactuals.
  - _Structural reason_: Its mechanism placed specialization inside retrained model parameters and routing rather than in a test-time transformation of the fixed generator's output support.
- `openalex:W7124117795` (arXiv (Cornell University) 2026): PALM learned interaction-centric affordance and continuous progress representations to improve long-horizon policy generation.
  - _Did not do_: It did not recover a local action-response basis from paired object-pose counterfactuals while leaving policy generation entirely frozen.
  - _Structural reason_: Its solution required learned affordance and progress machinery, not a label-free local probe of the existing conditioning interface.

**What changes when the gap closes.** Closing the gap would make frozen-policy recovery a support-extraction problem: a deployment could synthesize executable recovery chunks from matched counterfactual queries instead of collecting recovery demonstrations or updating weights. It would also separate decoder diversity from behavioral controllability, clarifying when learned recovery policies such as RecoveryChaining and RACER are necessary and when latent recovery directions can already be lifted from the base policy.

## Method
**Pipeline.** Restore a known pi0.5 failure state and obtain a clean H-step base action under a fixed decoder seed. Render symmetric positive and negative counterfactuals along four predefined physical scene axes, query the unchanged policy with the same seed, and central-difference each paired response. Map the four responses back through their corresponding inverse action-coordinate blocks and aggregate them into a clean-frame tangent q. Extrapolate q at 12 bounded signed scales around the base chunk, execute each candidate from the identical restored state, and evaluate whether the resulting physical transitions and task outcomes expand beyond Base and ordinary C3G.

### Matched Counterfactual Probe
*Fix a common state and seed, then measure the frozen policy's paired responses along four physical scene axes.*

1. **Anchor the matched query** (`S1`)
   - Load the recorded failure's complete simulator checkpoint and task instruction, reset the simulator to that checkpoint, and render the policy's native clean observation o without taking a control step. Set frozen pi0.5 to inference mode, hold its preprocessing and decoding settings fixed, set decoder seed $\xi $ once, and make exactly one clean query. Store $a⁽^{0}⁾$ as an $H\times D$ action tensor in the policy's native coordinate order, together with o, $\xi ,$ the checkpoint identifier, task instruction, horizon H, action dimension D, and observation/action metadata needed to reproduce the query.
   - _Why:_ A common state and seed remove rollout and decoding variation before measuring conditioning response.
2. **Probe paired physical counterfactuals** (`S2`)
   - Starting from the untouched checkpoint used in S1, instantiate four deterministic paired render-only perturbation operators. For every axis j, apply its positive and negative transforms independently to fresh copies of the same clean state, verify that simulator dynamics, task instruction, camera calibration, and all non-target attributes are unchanged, and serialize $o_{j}^{+}$ and $o_{j}^{-}$ in exactly the observation schema consumed by pi0.5. 【author decision: publish the four transformed scene attributes, both renderer transforms, each $\delta _{j}$ with units, preserved invariants, and the valid-pair check that define the local physical probes.】 Query both observations with the identical seed $\xi $ and identical decoding settings, obtain two $H\times D$ action tensors in the same coordinate order as $a⁽^{0}⁾,$ compute their elementwise same-seed central difference using the linked definition, and store one $d_{j}$ tensor plus the operator identifier, signed transforms, $\delta _{j},$ validity result, and query metadata for each axis.

*Same-seed central difference of the frozen policy's H-step action response along physical axis j.*
$$ d_j = \frac{\pi_{\theta}(o_j^{+};\xi)-\pi_{\theta}(o_j^{-};\xi)}{2\delta_j} \tag{1} $$

   - _Why:_ Symmetry cancels the even-order offset while the shared seed isolates sensitivity to the physical counterfactual rather than stochastic decoding.

### Tangent Alignment and Orbit Lifting
*Align the four responses into q and extrapolate it into 12 bounded, executable H-step action chunks.*

3. **Align and aggregate the tangent** (`S3`)
   - Represent every $d_{j}$ as an $H\times D$ tensor with the horizon and action-coordinate order fixed in S1. Apply the corresponding predefined $B_{j}^{-1}$ to the action-coordinate dimension, without mixing examples or horizon positions unless the declared operator explicitly does so, producing one clean-frame tensor $\tilde{d}_{j}$ per axis. 【author decision: publish each $B_{j}^{-1}$ as an explicit index map or linear operator, including signs, units, horizon handling, and coordinates left unchanged, thereby fixing the assumed physical-to-action correspondence.】 Compute each aligned tensor's Euclidean norm over all $H\times D$ entries, derive the norm weights and aggregate q exactly as defined by the linked equations, and record the Euclidean norm of the unnormalized aggregate before S4 normalizes it. Store q, its scalar energy, all four $\tilde{d}_{j}$ tensors, their norms and weights, and the mapping version identifier so the axis-to-block permutation control can replace only this correspondence.

*Map each response through its declared inverse action-coordinate block into the clean action frame.*
$$ \tilde d_j = B_j^{-1}d_j \tag{2} $$


*Aggregate four aligned responses into a norm-weighted task-aligned tangent q.*
$$ q = \sum_{j=1}^{4} w_j\tilde d_j,\qquad w_j = \frac{\|\tilde d_j\|_2}{\sum_{k=1}^{4}\|\tilde d_k\|_2+\varepsilon} \tag{3} $$

   - _Why:_ Coordinate alignment makes perturbation responses commensurate and exposes the load-bearing task-aligned tangent energy used by the prediction and permutation control.
4. **Lift a bounded action orbit** (`S4`)
   - Take the $H\times D$ base tensor $a⁽^{0}⁾$ and the $H\times D$ clean-frame aggregate q from S3, normalize q once over all $H\times D$ entries using the stabilizer in the linked definition, and broadcast each scalar $\alpha _{m}$ over that tensor. 【author decision: predeclare the ordered 12-value signed $\alpha _{m}$ vector, its units, symmetric range and spacing, and whether zero is excluded, without choosing values from execution outcomes.】 For $m=1\dots 12,$ add the scaled normalized tensor elementwise to $a⁽^{0}⁾,$ then clip every time-indexed action coordinate with the same per-coordinate lower and upper limits used by the pi0.5/LIBERO controller. Save each clipped $H\times D$ chunk a⁽ᵐ⁾ with m, $\alpha _{m},$ the unclipped tensor, a clipping mask and clipped fraction; no selector ranks or filters the 12 chunks.

*Construct a 12-member bounded orbit by extrapolating the normalized tangent at fixed, predeclared signed scales.*
$$ a^{(m)} = \operatorname{clip}_{\mathcal A}\!\left(a^{(0)}+\alpha_m\frac{q}{\|q\|_2+\varepsilon}\right),\quad m=1,\ldots,12 \tag{4} $$

   - _Why:_ Extrapolation deliberately leaves the seed-sampled support while clipping keeps every candidate executable under the original control interface.

### Rescue Evaluation
*Compare Base, C3G, and the tangent orbit through task success, physical transition classes, and the association with $\| q\| _{2}.$*

5. **Execute and classify rescue** (`S5`)
   - For each recorded failure checkpoint, create independent exact restores for Base, every ordinary C3G candidate, and all 12 tangent-orbit candidates; verify the pre-action checkpoint hash and task instruction match, execute exactly one H-step chunk through the same controller, and log the full resulting simulator state and the benchmark's task-success Boolean. Convert each resulting state to the feature record consumed by the existing tolerance-stable transition classifier and assign a class deterministically. 【author decision: identify and freeze that classifier's terminal-state feature schema, normalization, distance or equality predicate, tolerance vector, and cluster-assignment rule.】 At the failure-state level, mark tangent-orbit oracle-any success when any of its 12 executions succeeds, subtract the Base success indicator to obtain Base-relative rescue, and pair that value with the S3 tangent energy. Estimate whether rescue increases with energy using one predeclared association analysis across failure states. 【author decision: predeclare the association estimand and named estimator, unit of analysis, tie handling, and interval or test procedure for the binary rescue outcome.】 Report per-checkpoint candidate outcomes, transition classes, Base-relative rescue, energy, and the aggregate association; run the same records for ordinary C3G so all methods share the success and transition definitions.

*The load-bearing tangent energy and Base-relative oracle-any rescue used to connect mechanism strength to downstream success.*
$$ E_{\mathrm{tan}}=\|q\|_2,\qquad R_{\mathrm{any}}=\max_m \mathbf{1}[\operatorname{success}(a^{(m)})]-\mathbf{1}[\operatorname{success}(a^{(0)})] \tag{5} $$

   - _Why:_ The downstream metric tests productive support rather than action-space spread, while transition classes reveal whether the orbit actually escapes the failed behavior class.

## Reviewer concerns
- **Concern [non_blocking]:** Un-retrieved mechanism family flagged by the audit (parametric knowledge, not in the retrieved pool): The mechanism resembles local policy linearization / Jacobian-based control using zeroth-order finite differences; a dedicated scoop-check should query "finite-difference policy Jacobian" and "local behavioral controllability" in robot manipulation and test-time adaptation. — novelty vs this family is UNVERIFIED; run a targeted scoop-check on that vocabulary before investing.
  - **Response:** A targeted scoop-check must determine whether prior finite-difference policy-Jacobian or local behavioral-controllability work already uses paired physically structured scene renders, same-seed H-step VLA responses, inverse action-coordinate alignment, and direct frozen-policy orbit execution for recovery. The candidate's novelty survives only if that conjunction, rather than generic zeroth-order policy linearization, remains absent; until then the novelty claim is explicitly unverified.

