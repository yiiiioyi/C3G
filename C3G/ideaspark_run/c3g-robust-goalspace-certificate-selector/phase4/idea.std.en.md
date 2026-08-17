# Observation-Equivalent Physical Twins Expose Recovery Selector Limits

**Method.** Observation-Equivalent Twin Audit (OETA)

## Motivation
A recovery system may have several short action paths available, but it must choose one from the information visible before acting. If two physical states provide exactly the same visible input yet need different paths, no larger classifier can solve the problem: it must make the same decision on both.

Earlier work learns risk estimators, recovery policies, or latent dynamics models. Those methods improve prediction, but they do not first test whether the input given to the predictor contains enough information. OETA (Observation-Equivalent Twin Audit) tests that missing premise directly. It creates two simulator states with identical policy-visible bytes and different hidden object friction, executes the same frozen eight-arm library on both, and measures the value lost because an observation-only Selector cannot tell the twins apart.

Exact simulator restoration, frozen VLA services, atomic branch evidence, and repeat validation make this controlled test possible now. A positive gap means that the current interface is missing necessary physical information and further capacity-only Selector searches are unjustified. A zero gap rejects hidden friction as the explanation and leaves task-semantic or learned routing open without claiming that every hidden variable is irrelevant.

## Method
### M1-TwinConstruction
*Construct and validate physically different but policy-input-identical parent pairs.*

1. Create one frozen protocol file that lists every field the Selector may see, including dtype and shape, plus 18 experimental pairs split evenly across the three tasks and one identical-physics control pair per task. Resolve each task's target object to its MuJoCo collision geometry and record candidate-contract hashes, episode seeds, and friction multipliers 0.5 and 1.5. 【author decision: for objects with several collision geometries, choose one canonical geometry or the complete ordered geometry set; this decides whether one scalar or several object-level scalars change.】 Hash the protocol and coordinate list before any outcome is opened.
   - _Why:_ This defines what the Selector may use and prevents the experiment from choosing twins after seeing which candidates work.
2. Create two fresh simulator copies for each coordinate and restore exactly the same positions, velocities, controller caches, observable state, timestep, and random state. Copy the canonical MuJoCo friction array, then change only sliding-friction component 0 for the registered target geometry to $0.5 \mu $ on one side and $1.5 \mu $ on the other; do not change torsional friction, rolling friction, mass, geometry, or state. Refresh the model without taking an environment step and save byte hashes plus a full before/after field-difference list.
   - _Why:_ The two states then differ in one hidden contact parameter while their kinematic state and intended policy input remain fixed.
3. Use a separate validator to compare both twin sides without loading the construction code. Check positions, velocities, controller state, instruction bytes, candidate contracts, observation field order, every observation array's dtype, shape, and bytes, and the final provider-request payload. Accept a pair only when all Selector-visible inputs are exactly equal and the only model difference is the registered sliding-friction entry.

*The twin identity gate requires exact equality of every selector-visible input.*
$$ O(s_j^-)=O(s_j^+) \tag{1} $$

   - _Why:_ The Selector bound is valid only when the two inputs are genuinely indistinguishable.
4. For each twin side, perform three fresh restores and then 60 passive steps using action [0,0,0,0,0,0,-1]. Save object pose, target and support contacts, terminal state, controller-state hash, and observation hash at every step. Apply the already frozen drift, contact, terminal, and repeat-equality rules to each side separately, and keep the pair only when all six passive trajectories pass.
   - _Why:_ This prevents an invalid or drifting parent from being counted as evidence about Selector information.

### M2-SelectorCeiling
*Enumerate K8 and convert paired outcomes into the exact observation-only value ceiling.*

5. Create a fixed execution list containing pair ID, twin side, arm 0 through 7, and repeat 0 through 2, using the same repeat seed for matching twin sides. Each branch restores the registered state, checks the pre-action identity, runs the frozen intervention and frozen handoff policy, and atomically saves actions, states, contacts, events, and outcome. Infrastructure faults stop the run without retry, while unsuccessful tasks do not.
   - _Why:_ The complete paired K8 table supplies every counterfactual value needed by the bound without training a new model.
6. Convert every repeat-stable branch to the frozen binary task-success value. For each pair, test all eight choices under the rule that both twins must receive the same arm, then compare that best value with the value obtained when each twin may use its own best arm; their difference is $A_{j}.$ Keep all tied best arms, summarize $A_{j}$ over admitted pairs, and form the preregistered 95% pair-level bootstrap interval. 【author decision: choose percentile or bias-corrected and accelerated bootstrap, the number of resamples, and the random seed before outcomes.】 Never fill in missing or unstable cells.

*Best paired success attainable when the same arm must be used on both indistinguishable states.*
$$ V_{\mathrm{obs},j}=\max_{k\in\{0,\ldots,7\}}\frac{Y_j^{-,k}+Y_j^{+,k}}{2} \tag{2} $$


*Hidden-state oracle value and the exact aliasing gap.*
$$ V_{\mathrm{full},j}=\frac{\max_k Y_j^{-,k}+\max_k Y_j^{+,k}}{2},\qquad A_j=V_{\mathrm{full},j}-V_{\mathrm{obs},j}\ge 0 \tag{3} $$


*Every stochastic observation-only selector incurs at least the aliasing gap relative to the hidden-state oracle.*
$$ V(q\mid O_j)\le V_{\mathrm{obs},j}\;\Longrightarrow\;V_{\mathrm{full},j}-V(q\mid O_j)\ge A_j \tag{4} $$

   - _Why:_ $V_{obs}$ is the best value available when both twins must receive the same decision; the difference from $V_{full}$ is the exact information-loss floor.

### M3-ValidityAudit
*Use identical-physics controls and independent recomputation to validate the scientific route.*

7. For one control coordinate per task, create two sides that both keep canonical $\mu $ but still use separate branch IDs and matched repeat seeds. Run the same identity, passive, K8, and bound calculations. The two sides must have identical per-arm outcomes and $A_{j}$ must equal 0; otherwise the audit instrument is invalid and the hidden-friction result cannot be interpreted.
   - _Why:_ The control checks that nondeterminism or duplicate execution is not creating a false aliasing gap.
8. Build a separate read-only validator with independent hashing and independent code for the bound. It must reconstruct protocol and execution-order hashes, verify the one-field model difference and exact visible-input equality, check every passive and formal coordinate, recompute outcomes, ceilings, $A_{j},$ ties, controls, interval, and route, and confirm that no training, mutation, old branch reuse, automatic retry, Calibration, or Locked stage occurred.
   - _Why:_ Independent reconstruction makes the negative or positive scientific conclusion auditable and fail-closed.

