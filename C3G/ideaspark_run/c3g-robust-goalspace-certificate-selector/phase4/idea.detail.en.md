# Observation-Equivalent Physical Twins Expose Recovery Selector Limits

**Method.** Observation-Equivalent Twin Audit (OETA)

## Motivation
**Problem framing.** Any recovery system that selects a short intervention before returning control to a frozen policy faces two distinct questions: whether a predictor can fit the data, and whether the information exposed to that predictor can distinguish states that need different actions. The second question is logically prior. If two physical states yield exactly the same legal observation but have different best interventions, no increase in network size, regularization, or training labels can make an observation-only selector choose differently on those states.

Current recovery work largely learns risk estimators, local recovery policies, or latent counterfactual models. Failure Prevention Skills $(user_{ref}:arxiv_{id}:2305.02807)$ and RecoveryChaining $(user_{ref}:arxiv_{id}:2410.13979)$ therefore treat the observation-to-action relation as learnable, while model-based runtime monitoring $(user_{ref}:arxiv_{id}:2310.17552)$ augments it with learned dynamics. OETA isolates a narrower structural failure: under hidden contact physics, the legal observation itself may merge states whose frozen K8 utility tables disagree. The method measures that information loss directly rather than diagnosing another classifier after it fails.

**Why now.** Frozen VLA services and exact simulator-state reconstruction now make it possible to hold the complete policy-visible input byte-identical while intervening on one hidden physical parameter and replaying an immutable action library. Recent safety and recovery systems still rely on learned risk or model predictions, whereas the existing C3G infrastructure supplies atomic K8 branches, repeat checks, blind artifact access, and exact restoration; together these make a controlled observation-sufficiency audit technically possible without retraining the policy.

**Why prior work stopped.**
- `user_ref:arxiv_id:2305.02807` (robotics preprint 2023): Learning Failure Prevention Skills factorized task execution into risk estimators and learned prevention skills selected at runtime.
  - _Did not do_: It did not construct physically distinct states with identical selector inputs or bound the best performance achievable from those inputs.
  - _Structural reason_: Its formulation assumes risk is learnable from the provided state rather than treating observation sufficiency as an independently testable condition.
- `user_ref:arxiv_id:2410.13979` (IROS 2024): RecoveryChaining learned local recovery policies and the regions in which they should hand control back to a nominal controller.
  - _Did not do_: It did not enumerate one immutable intervention library on observation-equivalent hidden-physics twins.
  - _Structural reason_: Reward-bearing recovery rollouts support policy learning but do not isolate whether the observation map aliases incompatible recovery choices.
- `user_ref:arxiv_id:2310.17552` (CoRL-era preprint 2023): Model-based runtime monitoring learned latent dynamics and a failure classifier from robot rollouts and human interventions.
  - _Did not do_: It did not replace learned counterfactual prediction with a controlled paired-state construction and exact finite-library ceiling.
  - _Structural reason_: The work addresses prediction under partial observability, not a capacity-independent test of whether the chosen observation is sufficient for recovery selection.

**What changes when the gap closes.** A positive aliasing gap changes the research decision from 'train a better selector' to 'expose or acquire the missing physical information,' placing an exact limit on all selectors using the current interface. A zero gap is equally actionable: it rejects hidden friction as the explanation and keeps task-semantic or learned routing scientifically viable without claiming that all hidden variables are irrelevant.

## Method
**Pipeline.** OETA first freezes the selector-visible observation schema and an outcome-blind set of fresh parent coordinates. Each parent becomes a low/high-friction twin pair that differs in exactly one hidden MuJoCo field while retaining identical state and observation bytes, followed by exact identity and passive-stability gates. The frozen K8 library is then executed on both sides, yielding a paired utility table from which the observation-only ceiling and hidden-state oracle gap are computed exactly. Canonical/canonical twins and an independent validator distinguish real hidden-physics aliasing from repeat or infrastructure noise.

### M1-TwinConstruction
*Construct and validate physically different but policy-input-identical parent pairs.*

1. **Freeze the observable contract** (`S1`)
   - Write a canonical protocol JSON containing the ordered selector-visible fields and their dtypes/shapes, 18 experimental coordinates balanced as six per task, three canonical/canonical controls as one per task, episode seeds, target-object role resolution, candidate-contract hashes, friction multipliers [0.5,1.5], and all downstream gate constants. Resolve each target object to its MuJoCo collision geom identifier before hashing the inventory. 【author decision: choose one canonical collision geom or the full ordered collision-geom set for multi-geom objects; this fixes whether the intervention is one scalar or an object-level vector.】 Publish a canonical SHA256 over the JSON and coordinate JSONL.
   - _Why:_ Prevents outcome-guided twin selection and makes the bounded policy class explicit.
2. **Materialize one-field twins** (`S2`)
   - For each coordinate, instantiate two fresh copies of the registered LIBERO task, restore identical qpos, qvel, controller cache, observable state, timestep, and random-state payloads, then copy the canonical $geom_{friction}$ array. Set only sliding friction component index 0 for the registered target geom entry to $0.5 \mu $ on the minus side or $1.5 \mu $ on the plus side; leave torsional and rolling components unchanged. Run the existing post-restore forward/observable refresh without env.step, then serialize before/after model-field bytes, hashes, and a complete diff list that must contain only the authorized entry or entries.
   - _Why:_ Creates the hidden-physics intervention while holding kinematic state and policy inputs fixed.
3. **Prove input indistinguishability** (`S3`)
   - Implement a validator that reads the two published sidecars without importing the materializer and compares qpos, qvel, controller-closure fields, instruction bytes, candidate-contract manifests, observation field order, every observation array dtype/shape/bytes, and the concatenated provider-request payload. Require the equality equation linked to S3 and require the model diff inventory to equal the preregistered sliding-friction target exactly; reject on any missing field, NaN, extra diff, reordered field, or hash mismatch.

*The twin identity gate requires exact equality of every selector-visible input.*
$$ O(s_j^-)=O(s_j^+) \tag{1} $$

   - _Why:_ Exact O equality is the premise that converts classifier failure into an information bound.
4. **Gate passive physical validity** (`S4`)
   - From each identity-passing side, run exactly three fresh restores followed by 60 applications of the frozen passive action [0,0,0,0,0,0,-1]. Save target-object pose, target/support contact sets, terminal flag, closure and observation hash at every step. Apply the existing passive maximum-drift, support/contact, terminal, and three-repeat equality gates independently to both sides; admit a pair only if all six trajectories pass, and publish rejected pairs with reasons but no Candidate outcome.
   - _Why:_ Prevents unstable parent construction from masquerading as selector aliasing.

### M2-SelectorCeiling
*Enumerate K8 and convert paired outcomes into the exact observation-only value ceiling.*

5. **Enumerate frozen K8** (`S5`)
   - Build a deterministic execution-order JSONL over admitted pair ID, side $\in $ {minus,plus}, arm $k \in  {0,\dots ,7},$ and repeat $r \in $ {0,1,2}, with the same repeat seed on matching twin coordinates. For every branch, exact-restore the registered twin, verify the pre-action identity manifest, execute the immutable arm and frozen handoff policy, save actions/states/contacts/events/outcome atomically, and stop on provider, identity, restore, action, simulator, or filesystem failure without retry; scientific failure never stops the order.
   - _Why:_ Produces the complete counterfactual table without training or candidate mutation.
6. **Compute the aliasing ceiling** (`S6`)
   - After completion validation, map each repeat-stable branch to binary $Y_{j}^{z,k}$ using the frozen task success definition. For each pair, enumerate all eight same-arm averages to obtain the observation-only ceiling, separately maximize each twin side for the hidden-state oracle, subtract them to obtain $A_{j},$ and compute complete best-arm sets including ties. Aggregate $A_{j}$ only over admitted pairs, report the mean, count and task distribution of positive gaps, and construct the preregistered 95% pair bootstrap interval. 【author decision: freeze percentile or BCa bootstrap, the resample count, and the random seed before formal outcomes.】 Treat repeat disagreement, incomplete K8, or missing coordinates as validation failure rather than imputation.

*Best paired success attainable when the same arm must be used on both indistinguishable states.*
$$ V_{\mathrm{obs},j}=\max_{k\in\{0,\ldots,7\}}\frac{Y_j^{-,k}+Y_j^{+,k}}{2} \tag{2} $$


*Hidden-state oracle value and the exact aliasing gap.*
$$ V_{\mathrm{full},j}=\frac{\max_k Y_j^{-,k}+\max_k Y_j^{+,k}}{2},\qquad A_j=V_{\mathrm{full},j}-V_{\mathrm{obs},j}\ge 0 \tag{3} $$


*Every stochastic observation-only selector incurs at least the aliasing gap relative to the hidden-state oracle.*
$$ V(q\mid O_j)\le V_{\mathrm{obs},j}\;\Longrightarrow\;V_{\mathrm{full},j}-V(q\mid O_j)\ge A_j \tag{4} $$

   - _Why:_ Turns byte-level indistinguishability into the exact capacity-independent selector bound.

### M3-ValidityAudit
*Use identical-physics controls and independent recomputation to validate the scientific route.*

7. **Run identical-physics controls** (`S7`)
   - For each of the three control coordinates, materialize two sides with canonical $\mu $ on both while preserving separate branch IDs and matched repeat seeds, then run the identical S3–S6 pipeline. Require exact input identity, passive validity, repeat stability, identical per-arm outcome vectors across sides, and $A_{j}=0.$ Any violation publishes an invalid-instrument status and blocks the hidden-friction interpretation.
   - _Why:_ Separates the hidden-friction effect from duplicate execution noise or nondeterminism.
8. **Independently reproduce the route** (`S8`)
   - Implement an independent read-only validator with its own canonical JSON hashing and equation code. Reconstruct the protocol and execution-order hashes, recheck that every experimental pair has only the authorized model diff and exact O equality, verify all passive and formal coordinates, recompute Y tables, ceilings, $A_{j},$ tie sets, controls, bootstrap interval, and route precedence, and assert zero training, mutation, historical reuse, automatic retry, Calibration, or Locked execution.
   - _Why:_ Makes the scientific claim auditable and fail-closed.

## Reviewer concerns
- **Concern [non_blocking]:** Un-retrieved mechanism family flagged by the audit (parametric knowledge, not in the retrieved pool): POMDP observational aliasing, state abstraction/bisimulation and latent-context decision processes; scoop-check 'observation-equivalent states different optimal actions', 'perceptual aliasing policy regret', and 'hidden dynamics manipulation benchmark'. — novelty vs this family is UNVERIFIED; run a targeted scoop-check on that vocabulary before investing.
  - **Response:** A targeted full-text scoop check must establish that prior POMDP aliasing, bisimulation, or latent-context work has not already constructed byte-identical manipulation states, enumerated an immutable recovery library, and reported the same finite paired ceiling. If it has, OETA must be demoted to an application/diagnostic component rather than claimed as a new method.
- **Concern [non_blocking]:** Gap-closure reject-check borderline on gap 1 (C01 (Audit and Pivot an Assumption)): Relocating to a locus already exploited by published work — normalization statistics, activation-similarity losses, semantic concept triggers — collapses the novelty boundary unless the difference is 
  - **Response:** The defense is anchored in $core_{mechanism}'s$ exact O-byte identity and the finite O-measurable policy inequality, not merely in observing that a classifier fails. Novelty still rests on the controlled physical-twin instrument and frozen-library measurement; the elementary partial-observability principle is explicitly not claimed as new.

