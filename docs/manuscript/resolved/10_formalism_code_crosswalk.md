# Formalism-to-Code Crosswalk and Translation Methods {#sec:formalism-code-crosswalk}

The notation used in this crosswalk is fixed by [@sec:supplemental-notation]. In
particular, symbols in this section are translations of the glossary rather than
new local aliases.

The repository uses several kinds of formal description: typed operational contracts,
discrete recurrences, piecewise decision rules, executable invariants, AST-preservation
rules, optional SMT obligations, and probabilistic inference components. These formalisms
are complementary, but they are not interchangeable. A formula in a document is not a
property of the software until the variables, state transition, implementation mapping,
and verification boundary are made explicit.

The numeric values shown here are current implementation defaults or illustrative initial settings, not universal constants, fitted parameters, or empirical estimates. They are configurable and can be tuned or replaced through the corresponding runtime policy, configuration, or presentation inputs; after a change, regenerate the tests, tables, figures, and manuscript before interpreting the result. This section makes that translation chain inspectable.
It does not claim that every formalism has been connected to the Colony Kernel, and it
does not treat a shared word such as *trust*, *state*, or *policy* as evidence of
semantic equivalence.

## A five-link translation chain {#sec:crosswalk-method}

The crosswalk uses five links for every formal claim:

1. **Formal object.** State the mathematical or logical object, its variables, domains,
   and assumptions. If a probability model is intended, declare the sample space,
   likelihood, prior, posterior, and policy variables rather than naming a scalar as a
   posterior by analogy.
2. **Code representation.** Identify the typed value objects, enums, state holders, or
   functions that represent the object. The representation may be partial; that fact is
   recorded rather than inferred away.
3. **Translation mechanism.** State how the formal object is computed from or imposed on
   code: a constructor guard, state-transition function, recurrence, AST comparison,
   schema adapter, or sound symbolic encoding.
4. **Executable evidence.** Name the tests, replay artifacts, solver obligations, or
   generated outputs that exercise the translation. A test of a wrapper is not silently
   promoted to a proof of the wrapped system.
5. **Claim boundary.** State what the evidence supports and the strongest nearby claim it
   does not support. This final link prevents a local invariant from becoming a claim of
   safety, utility, biological equivalence, or production reliability.

This discipline follows design-by-contract and formal-methods practice
[@apt2003principles], while the retained configuration, source anchors, and generated
artifacts follow the broader requirements of reproducible and accountable computation
[@peng2011reproducible; @raji2020accountability; @buhl2024safetycases].

![Abbreviated evidence-oriented crosswalk from formal objects to typed code anchors, translation mechanisms, executable evidence, and claim boundaries. Every row prints its status; coloured strips provide a redundant navigation cue. Full, searchable wording follows in the adjacent manuscript tables. The visual records correspondence and missing links; it is not a proof graph or evidence of scientific equivalence.](../figures/formalism_code_crosswalk.png){#fig:formalism_code_crosswalk width=96% alt="7-row, three-column crosswalk linking each formal object and printed status to code translation, evidence, and a claim limit." aria-describedby="fig:formalism_code_crosswalk-description"}
<div id="fig:formalism_code_crosswalk-description" class="figure-long-description">Each row identifies a formalism and explicitly prints IMPLEMENTED, PARTIAL, or RESEARCH. The middle column abbreviates its typed code anchors and translation bridge; the final column abbreviates executable evidence and the strongest claim the evidence does not support. Alternating row shading and status-colour strips aid navigation, while the full wording remains available in searchable tables.</div>

![Current formalism-to-code inventory with 7 mappings: 4 implemented and 2 partial, with 1 research. The chart measures documented bridge status and evidence anchors, not theorem coverage or semantic equivalence. Segment labels and position redundantly encode the status counts.](../figures/formalism_coverage.png){#fig:formalism_coverage width=88% alt="Three vertical bars summarize implemented, partial, and research formalism mappings, with counts printed above each bar." aria-describedby="fig:formalism_coverage-description"}
<div id="fig:formalism_coverage-description" class="figure-long-description">Three separate vertical bars partition all 7 configured formalism mappings into IMPLEMENTED, PARTIAL, and RESEARCH bridge statuses. Each bar prints its status and count above the bar, while a legend repeats the categories. Height, order, text, and colour provide redundant encodings. The inventory counts documented mappings, not proved theorems or semantic equivalences.</div>

![Evidence-status matrix for the configured roadmap and formalism crosswalk. Status labels are generated from the active configuration and indicate what artifacts exist or remain conditional; they are not completion guarantees or measured implementation outcomes. Each row's marker position and printed status column carry the classification; colour is redundant.](../figures/research_status_matrix.png){#fig:research_status_matrix width=96% alt="Status dot matrix listing roadmap milestones and formalism mappings by labelled status columns, with one marker and row label per item." aria-describedby="fig:research_status_matrix-description"}
<div id="fig:research_status_matrix-description" class="figure-long-description">Rows name configured roadmap stages and formalism mappings. Each row places a single marker under its printed IMPLEMENTED, PARTIAL, NEXT, PLANNED, or RESEARCH column, so horizontal position and text define the status independently of colour. The matrix is a configuration-backed navigation aid, not evidence that conditional work is complete or empirically successful.</div>

The visual in [@fig:formalism_code_crosswalk] shows correspondence as a chain with
missing links, not as a proof graph. Every row prints its status, and the coloured
strip repeats that status as a secondary scanning cue. The visual abbreviates the
source-backed entries for print legibility; [@tbl:formalism-code-inventory] and
[@tbl:formalism-code-evidence] retain their complete searchable wording.

The inventory summary in [@fig:formalism_coverage] counts these documented statuses,
while [@fig:research_status_matrix] places the formalism rows beside the roadmap
milestones. Neither visualization measures theorem coverage; both are navigation and
claim-boundary aids.

## Current correspondence inventory {#sec:crosswalk-inventory}

The configured inventory contains 7 mappings:
4 implemented,
2 partial, and
1 research. The first table records the formal
layer and its current status; the second records the translation and evidence boundary.
Both tables are generated from
`docs/manuscript/config.yaml` and validated against the current repository paths before
rendering.

| ID | Mapping | Formal layer | Formal object | Status |
|:---|:---|:---|:---|:---|
| F0 | **Typed operational semantics** | State-transition contract | Proposal, verdict, reported consequence, and kernel state transition | Implemented |
| F1 | **Discrete dynamical recurrence** | Bounded state recurrence | x_(j,t+1)=max(0, x_(j,t)-ε_j) for a trace without new deposits | Implemented |
| F2 | **Piecewise decision semantics** | Rule system with hard overrides | Weighted score, hazard tiers, and EXECUTE/HOLD/REFUSE precedence | Implemented |
| F3 | **Runtime invariant predicates** | Executable design-by-contract checks | Bounds, monotone role thresholds, enum separation, and gate-weight conservation | Partial |
| F4 | **Structural code-change verification** | AST-preservation rules | No deletion of public functions, no removed parameters, and order-compatible signatures | Implemented |
| F5 | **SMT invariant proving** | Satisfiability-based proof obligation | C AND not(invariant) is unsatisfiable | Partial |
| F6 | **Probabilistic and Active Inference models** | Generative model, posterior, and policy evaluation | p(o,s), q(s), transition/observation models, preferences, and expected free energy | Research |
: Formalism inventory and implementation status. {#tbl:formalism-code-inventory}

| ID | Code anchor | Translation mechanism | Executable evidence | Claim boundary |
|:---|:---|:---|:---|:---|
| F0 | ActionProposal; GateResult; ColonyKernel / propose_action; ColonyKernel / record_outcome; run_paired_locality_replay | Dataclasses and enums define the vocabulary; kernel sequencing defines the transition boundary. | Typed construction, lifecycle sequencing, repeatable replay, and serialized result tests. | Establishes a replayable interface and control-flow contract, not semantic safety or execution attestation. |
| F1 | PheromoneStore / evaporate; PheromoneStore / tick; TraceField / sense | Per-signal metadata supplies epsilon; integer ticks apply the floored subtraction and delete depleted markers. | Decay, floor, compound-key isolation, and stress/property scenarios. | Supports the stated recurrence under declared inputs; it is not exponential forgetting, wall-clock decay, or biological pheromone chemistry. |
| F2 | ActuationGate / witness_state; ActuationGate / evaluate; FalsificationWorker / evaluate_plan | Named thresholds and ordered branches implement the piecewise policy; no opaque learned scorer is implied. | Boundary, precedence, monotonicity, and adversarial-vector tests. | Proves only the coded policy properties; the score is not a probability of safety, harm, or utility. |
| F3 | all_invariants_hold; ColonySignal / __post_init__; ResourceCost / __post_init__ | Predicates and constructor guards execute against live constants; a dedicated crosswalk test checks source alignment. | Direct invariant checks plus boundary regressions; cross-module coverage remains incomplete. | Runtime predicates detect selected violations for supplied states; they are not a complete proof of all kernel behaviors. |
| F4 | ChangeProposal; CodeChangeVerifier / verify; InvariantRule | Python source is parsed into ASTs and compared by pluggable rule functions before optional attestation. | Real-source AST regression tests for preserved public structure and custom rules. | Covers selected structural compatibility properties; it does not establish behavioral equivalence, security, or deployability. |
| F5 | KernelFormalSnapshot; runtime_obligations; prove_kernel_obligations | A solver-neutral obligation model and bounded kernel-specific Z3 encoding translate selected runtime bounds, weight conservation, pressure monotonicity, locality, and authorized linkage obligations into solver expressions. | Structured solver outcomes and counterexample handling are tested for the kernel-specific bounded encoding; the optional solver path reports unavailable when Z3 is absent. | The bridge proves or refutes the encoded bounded obligations; it does not establish whole-program refinement, production safety, or a proof of the Python kernel. |
| F6 | KernelProbabilisticAdapter; GenerativeModelSpec; BayesianNetwork; InferenceEngine / infer; VariationalFreeEnergy / compute; ActiveInferenceAgent | The explicit adapter declares kernel observations, latent states, priors, likelihoods, transitions, preferences, actions, and horizon while preserving the deterministic gate as the baseline. | Standalone Cerebrum tests and explicit adapter-schema tests; held-out posterior evaluation and production policy integration remain unexecuted. | The adapter is research plumbing, not an integrated Active Inference controller, calibrated safety model, or expected-free-energy implementation. |
: Translation, evidence, and claim boundaries for the formalism inventory. {#tbl:formalism-code-evidence}

[@tbl:formalism-code-inventory] is the status view; [@tbl:formalism-code-evidence] is
the evidence and limitation view. Keeping both views explicit prevents an implemented
row from being read as a universal proof.

The inventory distinguishes *representation* from *verification*. For example,
`ActiveInferenceAgent` and `InferenceEngine` provide probabilistic components, but their
presence does not connect them to the Colony Kernel's deterministic gate. Conversely, the
gate recurrence and the AST-preservation rules have executable bridges but do not imply
that the resulting policy is safe or optimal.

## How the formalisms compose {#sec:crosswalk-composition}

The useful relationship among the layers is a sequence of constrained translations:

**Operational semantics → recurrence.** Typed `ColonySignal`, `ActionProposal`, and
`GateResult` objects define the state vocabulary. `PheromoneStore` then supplies a
discrete transition for one part of that state. The recurrence is a projection of the
operational state, not a complete semantics for the kernel.

**Recurrence → decision rule.** The gate observes the projected local field and applies a
piecewise risk function plus hard overrides. Monotonicity of the recurrence or risk
function can be proved arithmetically while the composition, ordering, and side effects
still require integration tests.

**Decision rule → invariant predicate.** Bounds, threshold ordering, and weight
conservation can be stated as executable predicates. These predicates should import the
same runtime constants as the decision rule; copied constants create a second model that
can pass while the implementation changes.

**Invariant predicate → symbolic obligation.** An SMT bridge can prove a supplied
obligation such as $C\land\neg I$ being unsatisfiable. It proves the encoded obligation,
not the Python implementation, unless a sound state-to-symbol translation and a
correspondence theorem are supplied. The repository now includes a kernel-specific,
bounded encoding and a structured `unavailable` result when optional Z3 is absent; the
encoding remains evidence about the stated obligations, not a whole-program proof.

**Deterministic state → probabilistic model.** A probabilistic or Active-Inference model
must introduce random variables, likelihoods, priors, transition dynamics, preferences,
and an observation protocol. Deterministic pressure, trust, or gate scores may be
observations or interface projections, but they are not posteriors or expected free
energy without those definitions.

These relations are directional. A code path can instantiate a formal recurrence, while
an equation cannot by itself establish that a caller, scheduler, or persistence layer
actually follows the equation. The crosswalk therefore treats implementation evidence as
necessary for a code claim and formal definitions as necessary for a mathematical claim;
neither substitutes for the other.

## Integration research agenda {#sec:crosswalk-agenda}

The next work is deliberately staged so that each stronger connection depends on a
weaker one being replayable:

1. **State and trace schema.** The versioned ledger and replay schema now link proposal
   digest, gate verdict, execution authorization, execution receipt, outcome evidence,
   and actor. Focused tests cover replay, omission, duplication, nonce reuse, and
   unauthorized relinking; outcomes are not promoted to inference data automatically.
2. **Kernel-specific invariant encoding.** A solver-neutral contract and optional Z3
   backend now return proved, refuted, unknown, timeout, or unavailable states. The
   remaining research task is a broader correspondence audit across generated states.
3. **Refinement tests.** The independent reference interpreter and differential tests
   cover the current gate projection. More transition families should be added before
   claiming complete refinement.
4. **Probabilistic adapter.** The explicit adapter declares an observation model over
   externally observed and attested traces, a latent
   state space, priors, transition and observation models, preferences, and policy
   horizon. Keep the deterministic gate as a baseline and report calibration, held-out
   log loss, utility, refusal cost, and compute cost.
5. **Cross-formalism evidence bundle.** Publish the source commit, configuration and
   environment digests, seeds, inputs, raw traces, solver versions, generated tables and
   figures, and all negative or inconclusive results. Promotion requires the evidence
   bundle and the stated falsifier, not a plausible narrative.

The [@sec:research-roadmap] milestones are the release-level plan; this section is the
translation method that makes a milestone's formal and executable parts composable. A
future positive result may justify a stronger claim only after the relevant bridge is
implemented, independently replayed, and shown not to collapse into a test of the same
labels it is intended to validate.

## Scope and non-equivalence {#sec:crosswalk-limitations}

The current release establishes several local correspondences and exposes their gaps. It
does not provide a formal semantics for all modules, a proof-carrying build, a complete
refinement proof from Python to SMT, a causal model of outcomes, or an integrated Active
Inference controller. The appropriate scholarly claim is therefore methodological:
Codomyrmex provides a substrate in which formal objects, code anchors, tests, and claim
boundaries can be recorded together. Whether those connections produce better safety,
utility, calibration, or generalization remains an empirical question.
