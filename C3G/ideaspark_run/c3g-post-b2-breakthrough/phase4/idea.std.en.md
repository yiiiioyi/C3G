# Tangent-Orbit Lifting for Frozen-Policy Robot Recovery

**Method.** Tangent-Orbit Lifting (TOL)

## Motivation
The main problem is not simply a lack of random variety. In the difficult restored states where C3G fails, repeated decoding can keep producing the same kind of physical transition under the existing tolerance rule. More decoder seeds therefore do not necessarily create more task-relevant outcomes. Even so, the frozen policy may respond usefully to counterfactual scene changes through its visual input. Ordinary sampling neither measures this response nor extends it into new actions. The strict question is whether a small set of physically meaningful counterfactual queries, made at the same restored state while pi0.5, its weights, and its decoder remain fixed, can reveal a task-aligned action tangent that expands the executable action set beyond seed-sampled C3G.

This question is timely because recent systems make the missing ingredients clearer but still learn them. MoE-DP specializes generation by phase; PALM learns interaction affordances and progress; TCoT introduces intermediate recovery reasoning; and MIRTH develops temporal latent planning. At the same time, frozen pi0.5 and deterministic state restoration in MuJoCo/LIBERO allow matched counterfactual policy queries and exact replay without building a new training corpus. This makes it possible to test whether recovery structure is already present in the frozen policy's conditioning response and only needs to be exposed geometrically.

Prior recovery methods changed other parts of the system. RecoveryChaining learned local recovery actions from simulator rollouts and handed control back to a nominal controller, rather than directly extracting an H-step direction from paired queries to an unchanged vision-language-action policy. RACER used perturbation-induced corrections and rich language as supervision for a learned recovery policy, rather than turning same-seed symmetric responses into action chunks at inference time. MoE-DP put recovery specialization into retrained experts and a learned router, rather than transforming the output support of one fixed generator at test time. PALM learned affordance and progress representations, rather than using paired object-pose counterfactuals as a label-free local probe of a frozen policy.

If this gap is closed, recovery with a frozen policy becomes a problem of extracting executable support. A deployed system could create recovery chunks from matched counterfactual queries instead of collecting recovery demonstrations or updating weights. It would also separate decoder diversity from behavioral controllability, showing when learned recovery policies such as RecoveryChaining and RACER are needed and when useful recovery directions can already be lifted from the base policy.

## Method
### Matched Counterfactual Probe
*Fix a common state and seed, then measure the frozen policy's paired responses along four physical scene axes.*

1. Load the complete saved simulator checkpoint for one recorded C3G failure and its task instruction, reset to that checkpoint, and render the clean policy observation o without executing an action. Put frozen pi0.5 in inference mode, keep all input processing and decoding settings fixed, set decoder seed $\xi ,$ and query it once. Save the resulting H-step-by-D-action tensor $a⁽^{0}⁾$ together with o, $\xi ,$ the checkpoint identifier, instruction, horizon length H, action dimension D, and the observation and action metadata required to repeat the same query.
   - _Why:_ Using the same restored state and decoder seed removes rollout and decoding variation before the policy's response to conditioning is measured.
2. Create four deterministic positive/negative scene changes that alter only the rendered observation, not the saved simulator state or its dynamics. For each axis j, apply the positive and negative changes to separate fresh copies of the same clean state; check that the task instruction, camera calibration, dynamics, and every non-target scene attribute are identical; then encode $o_{j}^{+}$ and $o_{j}^{-}$ exactly as pi0.5 expects. 【author decision: publish the four changed physical attributes, the positive and negative rendering transforms, each magnitude $\delta _{j}$ with units, what must stay fixed, and the test for a valid pair.】 Query both with the same decoder seed $\xi $ and settings, subtract the two H-step-by-D-action outputs element by element, and divide by twice $\delta _{j}$ to obtain $d_{j}.$ Save each $d_{j}$ with its operator identifier, signed transforms, magnitude, validity result, and query metadata.

*Same-seed central difference of the frozen policy's H-step action response along physical axis j.*
$$ d_j = \frac{\pi_{\theta}(o_j^{+};\xi)-\pi_{\theta}(o_j^{-};\xi)}{2\delta_j} \tag{1} $$

   - _Why:_ The symmetric pair cancels the even-order offset, while the shared seed makes the measured change come from the physical counterfactual rather than random decoding.

### Tangent Alignment and Orbit Lifting
*Align the four responses into q and extrapolate it into 12 bounded, executable H-step action chunks.*

3. Treat every $d_{j}$ as an H-step-by-D-action tensor in the coordinate order fixed in step 1 (Load the complete saved $simulator\dots ).$ Transform its action coordinates with the matching inverse action-coordinate block $B_{j}^{-1}$ to obtain an aligned tensor $\tilde{d}_{j}$ in the clean action frame. 【author decision: publish every $B_{j}^{-1}$ as an explicit coordinate index map or linear transform, including signs, units, how it acts across the H horizon positions, and which coordinates remain unchanged.】 Measure each aligned tensor's Euclidean norm over all entries, use those norms to compute the linked weights, and take their weighted sum to form q. Before normalizing q for the next step, save its Euclidean norm as the tangent energy. Also save all aligned tensors, norms, weights, and the mapping version so the permutation control changes only the axis-to-action correspondence.

*Map each response through its declared inverse action-coordinate block into the clean action frame.*
$$ \tilde d_j = B_j^{-1}d_j \tag{2} $$


*Aggregate four aligned responses into a norm-weighted task-aligned tangent q.*
$$ q = \sum_{j=1}^{4} w_j\tilde d_j,\qquad w_j = \frac{\|\tilde d_j\|_2}{\sum_{k=1}^{4}\|\tilde d_k\|_2+\varepsilon} \tag{3} $$

   - _Why:_ Alignment makes responses from different physical axes comparable. Their combined task-aligned tangent energy is the load-bearing quantity used by the prediction and the permutation control.
4. Use the H-step-by-D-action base tensor $a⁽^{0}⁾$ and the aligned aggregate q from step 3 (Treat every $d_{j}$ as $an\dots ).$ Normalize q once using all its entries, multiply it by each scalar $\alpha _{m},$ and add the result element by element to $a⁽^{0}⁾.$ 【author decision: predeclare the ordered list of 12 signed $\alpha _{m}$ values, their units, symmetric range and spacing, and whether zero is excluded; do not choose them after observing executions.】 For each of the 12 results, clip every action coordinate at every horizon position to the controller's existing pi0.5/LIBERO lower and upper limits. Save the clipped chunk a⁽ᵐ⁾, its index and scale, the unclipped values, a Boolean clipping mask, and the fraction of entries clipped; execute all 12 rather than ranking or filtering them.

*Construct a 12-member bounded orbit by extrapolating the normalized tangent at fixed, predeclared signed scales.*
$$ a^{(m)} = \operatorname{clip}_{\mathcal A}\!\left(a^{(0)}+\alpha_m\frac{q}{\|q\|_2+\varepsilon}\right),\quad m=1,\ldots,12 \tag{4} $$

   - _Why:_ Extrapolation moves beyond the seed-sampled support, while clipping keeps every candidate executable through the original control interface.

### Rescue Evaluation
*Compare Base, C3G, and the tangent orbit through task success, physical transition classes, and the association with $\| q\| _{2}.$*

5. For every recorded failure checkpoint, make separate exact restores for Base, each ordinary C3G candidate, and all 12 tangent-orbit candidates. Confirm that every replay has the same pre-action checkpoint and task instruction, execute exactly one H-step chunk through the same controller, and save the complete resulting simulator state and the benchmark's task-success true-or-false value. Turn each resulting state into the feature record required by the existing tolerance-stable physical-transition classifier, then assign its class deterministically. 【author decision: identify and freeze the classifier's final-state features, feature scaling, comparison rule, tolerance values, and class-assignment procedure.】 For each failure state, mark tangent-orbit oracle-any success if at least one of its 12 candidates succeeds, and subtract the Base success value to obtain Base-relative rescue; pair this rescue value with the tangent energy saved in step 3 (Treat every $d_{j}$ as $an\dots ).$ Use one analysis declared in advance to test whether rescue increases as energy increases. 【author decision: predeclare the association quantity and named estimator, the unit counted as one observation, handling of tied values, and the confidence interval or statistical test for the binary rescue result.】 Report every candidate outcome and transition class plus each checkpoint's rescue and energy, and apply the same definitions to ordinary C3G.

*The load-bearing tangent energy and Base-relative oracle-any rescue used to connect mechanism strength to downstream success.*
$$ E_{\mathrm{tan}}=\|q\|_2,\qquad R_{\mathrm{any}}=\max_m \mathbf{1}[\operatorname{success}(a^{(m)})]-\mathbf{1}[\operatorname{success}(a^{(0)})] \tag{5} $$

   - _Why:_ Task success tests whether the added support is useful rather than merely spread out in action space. The transition classes show whether the orbit leaves the failed behavior class.

