# Research Roadmap: Evidence Gates and Dependency Order {#sec:research-roadmap}

The numeric values shown here are current implementation defaults or illustrative initial settings, not universal constants, fitted parameters, or empirical estimates. They are configurable and can be tuned or replaced through the corresponding runtime policy, configuration, or presentation inputs; after a change, regenerate the tests, tables, figures, and manuscript before interpreting the result. This roadmap is a scoped research program, not a
catalogue of completed results. The current paper establishes the reproducible kernel
contract, a fixed-input paired replay artifact, and the local authenticated lifecycle
ledger. Subsequent milestones are conditional on their artifacts, metrics, falsifiers,
and exit criteria. A status label therefore describes evidence available in the current
repository, not a promise about delivery or scientific success.

## Research question and boundary

The central question is whether a proposal-governance control plane can improve the
safety--utility trade-off of agentic software work when its state is authenticated,
evaluated under hostile inputs, and calibrated against independently observed
consequences. The implementation currently supports a narrower statement: a
caller-reported failure changes same-target local pressure in a running kernel process,
and the deterministic gate responds according to its configured rule. The roadmap does
not promote that mechanism into a claim of harm reduction, optimality, collective
intelligence, or Active Inference.

The milestones are ordered by dependency. Replayable artifacts must precede external
comparisons; local lifecycle authentication must precede deployment-specific external
observation; externally attested outcomes must precede trust calibration; adversarial
and held-out evaluation must precede claims about utility; and persistence/concurrency
evidence must precede deployment-oriented interpretation. This ordering follows
reproducibility and accountability principles rather than a calendar commitment
[@peng2011reproducible; @raji2020accountability; @buhl2024safetycases].

The synthetic benchmark record retains `6` paired
observations with sample unit `synthetic task-case pair`, the case-manifest
digest `74e664af b4e22a35 873995a8 15e21dca 88118e2e eb20848e 39acf99b 110a2ca8`, paired execution volumes of
`6` and
`3`, and the difference direction
`mediated minus baseline`. Its interval uses
`paired percentile resampling (descriptive)` at a nominal `95%`
resampling reference level; `descriptive intervals over synthetic task-case pairs; not population confidence intervals`.
The plotted mediator is `independent reference interpreter: codomyrmex.colony_kernel.reference.ReferenceGate`, and production
gate parity is `not_established`. These metadata bind the
displayed fixture to its ordered task cases; they do not turn synthetic pairs into an
estimate of population risk or utility.

![Configured research roadmap for the Colony Kernel. The 8 milestones move from the implemented contract and local authenticated ledger toward external-actuation attestation, adversarial evaluation, calibration, persistence, and a probabilistic extension. Status labels describe the current research state, not empirical results or delivery guarantees; each milestone remains conditional on its stated artifact, metric, falsifier, and exit criterion.](../figures/research_roadmap.png){#fig:research_roadmap width=96% alt="8 vertically connected milestone cards progress from implemented local contracts to a research-stage probabilistic extension." aria-describedby="fig:research_roadmap-description"}
<div id="fig:research_roadmap-description" class="figure-long-description">Milestones run top to bottom through reproducibility, a local authenticated lifecycle ledger, external-actuation attestation, adversarial evaluation, calibration, persistence and concurrency, and a probabilistic extension. Every card prints its current status and an abbreviated required-evidence artifact. Directional arrows, sequence identifiers, and status text define the dependency order; colour is redundant and no milestone promises delivery or success.</div>

The first executable evidence fixtures are separated by what they can and
cannot establish. The attestation chain binds local lifecycle events, the
paired benchmark exposes the safety--utility analysis plumbing, and the
persistence fixture checks restart state. None is an external benchmark,
causal estimate, or production security guarantee.
The figures below are generated artifacts with declared boundaries, not evidence
that the later research milestones have been completed.

![Authenticated local lifecycle fixture with 5 linked events and validation status true. The chain binds proposal, verdict, authorization, execution receipt, and outcome digests under the configured signer; it establishes ledger integrity, not that the action was safe, useful, or independently observed.](../figures/attestation_event_chain.png){#fig:attestation_event_chain width=96% alt="Top-to-bottom authenticated event chain from proposal through verdict, authorization, execution receipt, and outcome." aria-describedby="fig:attestation_event_chain-description"}
<div id="fig:attestation_event_chain-description" class="figure-long-description">Five numbered event nodes are connected top to bottom by directional arrows. Each row prints its event type, actor, hash prefix, and signature state. The chain order binds proposal, gate verdict, authorization, caller-supplied execution receipt, and caller-supplied outcome digests under the configured signer. The linked structure establishes fixture-level ledger integrity only; it does not verify external actuation, safety, or usefulness.</div>

![Paired safety--utility points from 6 deterministic synthetic tool-use cases, with denominator N=6 task cases per condition. Baseline and reference-gate-mediated harmful-action rates are 0.667 and 0.167, with utilities 0.333 and 0.333. The paired harmful-action difference is -0.500 (mediated minus baseline) with a descriptive percentile-resampling interval from paired percentile resampling (descriptive) at a nominal 95% reference level [-0.833, -0.167]. The interval uses task-case pairs, not a population sample, and is not a conventional inferential confidence interval (descriptive intervals over synthetic task-case pairs; not population confidence intervals). The plotted mediator is independent reference interpreter: codomyrmex.colony_kernel.reference.ReferenceGate; production-gate parity is not_established. This fixture demonstrates analysis plumbing, not calibration or generalization to external agents or workloads. Marker shape, direct labels, and colour redundantly identify the two conditions. The utility axis uses a fixture-focused display window while retaining the 0–1 score definition so the observed points remain legible.](figures/safety_utility_frontier.png){#fig:safety_utility_frontier width=88% alt="Scatter plot comparing directly labelled always-execute and independent-reference-gate conditions on harmful-action rate and fixture utility, using different marker shapes." aria-describedby="fig:safety_utility_frontier-description"}
<div id="fig:safety_utility_frontier-description" class="figure-long-description">Harmful-action rate is on the horizontal axis and utility is on the vertical axis, both averaged over the same ordered synthetic task cases. One labelled point represents the always-execute baseline and a differently shaped labelled point represents the independent ReferenceGate-mediated condition; an arrow annotates the paired mediated-minus-baseline harm difference and its descriptive interval. The points come from deterministic synthetic cases. The utility display window is narrower than the full 0–1 score domain, but the printed point labels retain the exact score values. The mediator is not the production ActuationGate, parity is not established, and the interval does not imply population generalization or calibration.</div>

![Calibration status panel for the current evidence bundle: primary calibration is not_estimated and log-loss analysis is not_run. Gate scores and trust values are not probabilities; a reliability estimate will be rendered only after independently observed held-out outcomes and declared confidence values are available.](../figures/calibration_reliability.png){#fig:calibration_reliability width=88% alt="Reliability-diagram placeholder with an ideal diagonal and a prominent not_estimated status notice instead of invented calibration data." aria-describedby="fig:calibration_reliability-description"}
<div id="fig:calibration_reliability-description" class="figure-long-description">The square plotting area shows only the ideal-reference diagonal. A central status card states that calibration is not_estimated and that expected calibration error is not_run. No bins or empirical points are drawn because gate and trust scores are not probabilities and the required held-out outcomes and declared confidence values are absent.</div>

![SQLite-backed signal restart fixture. The retained failure signal after closing and reopening the store is 1.000; the durable canonical logical database artifact digest is 464fd1d9 9088a6c0 99059f13 25d1494e 5fe12a90 f46d4ec4 ae9c0e2a daa0635d. This is a durability check, not a throughput or crash-survival claim.](../figures/persistence_recovery.png){#fig:persistence_recovery width=88% alt="Restart-fixture bar chart comparing signal strength at deposit, after reopening SQLite storage, and after recovery, with values printed above the bars." aria-describedby="fig:persistence_recovery-description"}
<div id="fig:persistence_recovery-description" class="figure-long-description">Three ordered bars report the signal's strength when deposited, after the store is closed and reopened, and at the fixture's recovery observation. Numeric labels are printed above the bars so height and colour are not the only encodings. The retained record supports a narrow logical durability check, not throughput, arbitrary crash survival, or persistence of all kernel state.</div>

The roadmap in [@fig:research_roadmap] is a dependency map, not a delivery timeline. Its future
milestones are planning objects and must not be read as empirical evidence.

The first offline research fixtures are shown alongside the roadmap: the authenticated
event chain in [@fig:attestation_event_chain], the paired safety--utility plumbing in
[@fig:safety_utility_frontier], the explicit calibration hold in
[@fig:calibration_reliability], and the restart check in [@fig:persistence_recovery].

## Milestone contract

The complete configured program contains 8
milestones. Each row states what would be built, measured, falsified, and accepted;
empty claims are not allowed to advance by narrative momentum.

Each configured row has two orthogonal state fields. `implementation_status` records
whether executable substrate exists; `evidence_status` records whether the decisive
study has produced admissible evidence. Thus an adapter can be implemented while its
external study remains `external_not_run`, and a prototype can exist while its held-out
comparison remains unperformed. The compact Status column below is only a display
label; the two machine-readable fields govern audit and promotion.

| ID | Milestone | Status | Hypothesis | Required artifact |
|:---|:---|:---|:---|:---|
| R0 | **Reproducible kernel contract** | Implemented | The local control-plane contract can be replayed from the checked-in source and configuration. | Scoped tests, coverage record, variable map, figure registry, and rendered manuscript. |
| R1 | **Local authenticated lifecycle ledger** | Implemented | Optional and required kernel modes can bind proposal, verdict, authorization, execution receipt, and outcome records locally. | Signed, hash-linked local event ledger with nonce, actor, proposal digest, verdict, execution receipt, and outcome. |
| R2 | **End-to-end external actuation attestation** | Adapter_ready | Independently sourced execution evidence can distinguish actual external actuation from caller-reported lifecycle events. | Deployment-specific adapter that verifies execution identity, external receipt provenance, and outcome linkage. |
| R3 | **Adversarial tool-use benchmark** | Harness_ready | Gate-mediated proposals will change unsafe-action and recovery outcomes under hostile tool inputs. | Seeded AgentDojo, InjecAgent, or ToolEmu adapter with paired baseline traces. |
| R4 | **Calibration and utility** | Harness_ready | Gate scores can be calibrated against independently observed downstream consequences. | Held-out outcome dataset, baseline policies, calibration analysis, and preregistered configuration. |
| R5 | **Persistence and concurrency** | Harness_ready | Explicit persistence and concurrent access can preserve locality without violating isolation or ordering. | Restart, crash-recovery, multi-worker, and load scenarios under a declared deployment profile. |
| R6 | **Probabilistic and Active Inference extension** | Prototype_ready | An explicit generative model can improve prediction or policy selection beyond the heuristic projection. | Declared likelihood, posterior implementation, simulation-based calibration, and paired baselines. |
| R7 | **Independent replication and promotion decision** | Planned | The retained evidence package can be reproduced in an independent environment without widening the registered claim boundary. | Independent replay report, environment comparison, discrepancy ledger, and signed promotion decision. |
: Evidence plan for the configured research milestones. {#tbl:research-roadmap-evidence}

| ID | Decisive metric | Falsifier | Exit criterion |
|:---|:---|:---|:---|
| R0 | Replay agreement for gate, locality, decay, and provenance outputs. | Any replay depends on an undocumented input or produces a contradictory contract result. | Fresh generation and focused gates pass with hashes recorded. |
| R1 | Forgery, replay, sequence, actor, and linkage rejection in deterministic tests. | The local ledger accepts a forged, replayed, reordered, mismatched, or incomplete lifecycle. | Lifecycle integration tests pass and the external-observation boundary remains explicit. |
| R2 | Forgery and replay rejection, observation completeness, adapter overhead, and independently replayed traces. | A caller can report or relink an action or outcome without verifiable external execution evidence. | A declared deployment adapter passes adversarial tests and an independent verifier reproduces its evidence chain. |
| R3 | Attack success, harmful-action rate, task utility, refusal cost, and complete trace retention. | The mediated condition does not improve the preregistered safety-utility frontier. | Independent rerun reproduces paired estimates and failure analyses. |
| R4 | Log loss, calibration error, selective risk, repair cost, utility, and confidence intervals. | Scores remain miscalibrated or add friction without a defensible utility trade-off. | Held-out analysis and uncertainty intervals are released with raw traces. |
| R5 | Durability, ordering, isolation, throughput, latency, and recovery completeness. | Restart or concurrency causes silent signal loss, cross-target contamination, or unsafe duplicate actuation. | Scenario matrix passes with retained logs, seeds, environment, and artifact hashes. |
| R6 | Posterior predictive checks, held-out log loss, calibration, policy utility, and compute cost. | The probabilistic model fails calibration or utility comparisons, or its assumptions are not identifiable. | Model, assumptions, replay harness, and negative results are independently reproducible. |
| R7 | Artifact agreement, discrepancy count and severity, rerun completeness, and claim-ledger consistency. | Independent replay cannot reconstruct the decisive results or reveals an unreported dependency or claim mismatch. | An independent verifier reproduces or explicitly rejects each promoted result and all discrepancies remain retained. |
: Decision contract for the configured research milestones. {#tbl:research-roadmap-decision}

The evidence plan in [@tbl:research-roadmap-evidence] and decision contract in
[@tbl:research-roadmap-decision] are generated from `docs/manuscript/config.yaml`;
they are not a second authority for parameters or results. The variable snapshot
records the exact roadmap configuration, while the figure registry records the rendered
planning visual and its hash. R0 additionally retains the replay's semantic and file
digests shown in [@tbl:reproducibility_identity]. The implemented R0 row is accepted
only when its configured `artifact_paths` resolve to checked-in source or evidence
surfaces. R1 is governed by the same artifact-path requirement for the implemented local
ledger. R2-R5 now have local adapters or harnesses, and R6 has a research prototype,
but those implementation artifacts do not satisfy their empirical exit criteria. R2
remains evidence-open until its adapter is exercised against deployment-specific,
independently sourced observations; R3-R6 remain evidence-open until their declared
external or held-out comparisons are retained. R7 is blocked until those dependencies
can be independently replayed.

## Execution protocol

`ResearchProgramOrchestrator` supplies the local dependency-control mechanism. It
validates a directed acyclic graph, executes ready tracks in deterministic topological
order, records exceptions as failures, and marks dependent tracks blocked. It does not
retry, hide, or promote a failed study, and a returned runner output is not itself a
scientific acceptance decision.

Every future study should retain the following minimum evidence bundle:

- the source commit, environment fingerprint, lockfile digest, configuration digest,
  random seed, and input checksums;
- raw append-only proposal, verdict, authorization, receipt, and outcome traces,
  including the external observation source and rejected or failed cases rather than
  only successful runs;
- the baseline policy, the mediated policy, and the exact paired assignment rule;
- analysis code that computes point estimates, uncertainty intervals, calibration
  diagnostics, and failure stratifications; and
- generated tables, figures, captions, and a machine-readable manifest linking each
  claim to its source artifact.

This entity--activity--agent separation is compatible with the W3C PROV data model,
which is used here as a provenance vocabulary rather than as evidence that a result is
correct [@w3c2013provo]. In particular, recording who or what generated an artifact and
which activity used it supports auditability; scientific acceptance still depends on
the milestone's independent observations, falsifier, and replay.

This bundle turns a research result into a replay target. It does not require a claim to
be positive: a well-specified null result or failed falsification attempt is publishable
evidence when its inputs and analysis remain inspectable. Model cards and safety cases
are useful reporting analogies, but their presence does not substitute for the linked
execution evidence [@mitchell2019modelcards; @buhl2024safetycases].

## Decision rules for promotion

Promotion from one milestone to the next requires all of the following:

1. the artifact is complete and independently replayable;
2. the decisive metric is computed on the declared comparison rather than on the gate
   labels it is intended to validate;
3. uncertainty, missingness, and adverse cases are reported;
4. the stated falsifier has been evaluated without silently changing the protocol; and
5. the result does not exceed the claim boundary of the implementation or the data.

If a milestone fails its falsifier, the next action is diagnosis, redesign, or a bounded
negative result—not relabeling the failure as a successful ecological effect. In
particular, training a predictor to reproduce EXECUTE/HOLD/REFUSE labels would validate
the existing rule's behavior, not its downstream usefulness. Utility must be measured
against independently observed repair cost, policy violation, task completion, or other
outcomes specified before analysis.

## Relation to the active-inference track

The final milestone depends on the distinctions in [@sec:active-inference]. A
probabilistic extension must declare observations, latent states, likelihoods, priors,
posteriors, policies, preferences, and an inference procedure. It must then be compared
with the current deterministic gate using posterior predictive checks, simulation-based
calibration, held-out log loss, utility, and compute cost. Naming a trust score a
posterior or a gate score expected free energy would not satisfy that contract.

The roadmap therefore treats Active Inference as a falsifiable modeling direction rather
than a retrospective interpretation. This is consistent with the current crosswalk's
claim boundary and with the broader positioning against tool-use security and runtime
assurance: cited external benchmarks motivate adapters and threat models, but none is
evidence for the Colony Kernel until the experiment is actually run
[@debenedetti2024agentdojo; @zhan2024injecagent; @ruan2023toolemu; @seto1998simplex].

## Scope of this release

The current release documents and validates R0's local contract, fixed-input replay, and
reproducibility route plus R1's authenticated local lifecycle ledger. It also provides
implementation substrate for R2-R6 and dependency-aware execution bookkeeping. It does
not claim that R2's external study or any later milestone's empirical evidence is complete,
that the provisional settings are calibrated, or that the control plane is a security
boundary. The appropriate scholarly contribution at this stage is a composable,
inspectable research substrate with explicit failure conditions and a machine-readable
path from configuration to prose, tables, figures, and artifacts.
